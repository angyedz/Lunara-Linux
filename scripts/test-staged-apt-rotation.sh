#!/usr/bin/env bash
# Offline rotation/expiry/recovery rehearsal. No sudo, installs, or publication.
set -euo pipefail
export LC_ALL=C
umask 022
source_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
deb=$(realpath -e -- "${1:?Usage: bash scripts/test-staged-apt-rotation.sh PACKAGE.deb}")
work=$(mktemp -d)
cleanup() {
    for name in old new; do
        if [[ -d "$work/$name-key" ]]; then
            gpgconf --homedir "$work/$name-key" --kill gpg-agent || true
        fi
    done
    rm -rf -- "$work"
}
trap cleanup EXIT
chmod 0755 "$work"
mkdir "$work"/{sources,empty,cache}
: > "$work/status"
: > "$work/preferences"

new_key() {
    local name=$1 home="$work/$1-key" fingerprint
    install -d -m0700 "$home" || return
    gpg --no-options --homedir "$home" --batch --pinentry-mode loopback --passphrase '' \
        --quick-generate-key "Lunara rotation $name <test-$name@example.invalid>" ed25519 sign 1d || return
    fingerprint=$(gpg --no-options --homedir "$home" --batch --with-colons --list-secret-keys |
        awk -F: '$1=="fpr" && !found {print $10; found=1}') || return
    [[ "$fingerprint" =~ ^([[:xdigit:]]{40}|[[:xdigit:]]{64})$ ]] || return 1
    gpg --no-options --homedir "$home" --batch --export "$fingerprint" > "$work/$name.gpg" || return
    test -s "$work/$name.gpg" || return
    printf '%s\n' "$fingerprint"
}
old_key=$(new_key old)
new_key_fingerprint=$(new_key new)
test "$old_key" != "$new_key_fingerprint"
cat "$work/old.gpg" "$work/new.gpg" > "$work/overlap.gpg"

old_version=$(dpkg-deb -f "$deb" Version)
new_version="${old_version}+rotate1"
bash "$source_root/scripts/build-lpkg-deb.sh" "$work/new.deb" "$new_version"
dpkg --compare-versions "$old_version" lt "$new_version"
epoch=$(date +%s)
stage() {
    local input=$1 snapshot=$2 key_home=$3 fingerprint=$4 stamp=$5
    SOURCE_DATE_EPOCH="$stamp" bash "$source_root/scripts/stage-lpkg-apt.sh" \
        "$input" "$work/$snapshot" "$key_home" "$fingerprint"
}
stage "$deb" old-snapshot "$work/old-key" "$old_key" "$epoch"
stage "$work/new.deb" new-snapshot "$work/new-key" "$new_key_fingerprint" "$epoch"
stage "$work/new.deb" expired-snapshot "$work/new-key" "$new_key_fingerprint" "$((epoch - 8 * 86400))"
# An expired snapshot must fail on validity, not because its signer is wrong.
gpgv --keyring "$work/new.gpg" "$work/expired-snapshot/InRelease"
cp -a -- "$work/new-snapshot" "$work/corrupt-snapshot"
python3 - "$work/corrupt-snapshot" <<'PY'
from pathlib import Path
import sys

package, = Path(sys.argv[1]).glob("pool/*/*.deb")
with package.open("r+b") as stream:
    first = stream.read(1)
    stream.seek(0)
    stream.write(bytes([first[0] ^ 1]))
PY

# Use an isolated client, not the host's apt hooks, keyrings or configuration.
printf 'Dir::Etc::Parts "/dev/null";\nDir::Etc::main "/dev/null";\n' > "$work/apt.conf"
export APT_CONFIG="$work/apt.conf"
opts=(-o Dir::Etc::sourcelist=/dev/null -o "Dir::Etc::sourceparts=$work/sources"
      -o "Dir::Etc::trusted=$work/empty/unused.gpg" -o "Dir::Etc::trustedparts=$work/empty"
      -o "Dir::Etc::preferences=$work/preferences" -o "Dir::Etc::preferencesparts=$work/empty"
      -o "Dir::State::status=$work/status" -o "Dir::State::lists=$work/lists"
      -o "Dir::Cache=$work/cache" -o APT::Update::Error-Mode=any
      -o Acquire::Check-Date=true -o Acquire::Check-Valid-Until=true
      -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false)
publish() {
    ln -s -- "$work/$1" "$work/next"
    mv -Tf -- "$work/next" "$work/current"
}
trust() {
    printf 'Types: deb\nURIs: file:%s\nSuites: ./\nSigned-By: %s\n' \
        "$work/current" "$work/$1.gpg" > "$work/sources/lunara.sources"
}
refresh() {
    # Never let a cached index make a stale or rejected snapshot look healthy.
    rm -rf -- "$work/lists" && mkdir "$work/lists" || return
    apt-get "${opts[@]}" update
}
assert_candidate() {
    local version=$1
    apt-cache "${opts[@]}" policy lunara-lpkg |
        awk -v expected="$version" '/Candidate:/ && $2 == expected {found=1} END {exit !found}'
}
reject_snapshot() {
    local why=$1 regex=$2
    if refresh > "$work/rejected.log" 2>&1; then
        echo "APT unexpectedly accepted $why" >&2
        exit 1
    fi
    grep -Ei -- "$regex" "$work/rejected.log" || { cat "$work/rejected.log" >&2; exit 1; }
    echo "APT rejected $why"
}
fetch_package() {
    local version=$1 directory=$2
    mkdir "$directory" || return
    (cd -- "$directory" && apt-get "${opts[@]}" download "lunara-lpkg=$version")
}
assert_download() {
    local version=$1 input=$2 directory=$3
    fetch_package "$version" "$directory"
    local packages=("$directory/"*.deb)
    test "${#packages[@]}" -eq 1
    cmp -- "$input" "${packages[0]}"
}

# Move clients to an overlap ring before switching the archive signer.
publish old-snapshot
trust old
refresh
assert_candidate "$old_version"
trust overlap
refresh
assert_candidate "$old_version"

publish new-snapshot
trust old
reject_snapshot 'new signer without overlap' 'NO_PUBKEY|not signed|Missing key|public key is not available'
trust overlap
refresh
assert_candidate "$new_version"
assert_download "$new_version" "$work/new.deb" "$work/dual-download"

# After the migration, retire the first key and keep it rejected even during recovery.
trust new
refresh
assert_candidate "$new_version"
publish old-snapshot
reject_snapshot 'retired signer' 'NO_PUBKEY|not signed|Missing key|public key is not available'
publish expired-snapshot
reject_snapshot 'signed but expired metadata' 'Release file .*expired|invalid since'

publish corrupt-snapshot
refresh
assert_candidate "$new_version"
if fetch_package "$new_version" "$work/bad-download" > "$work/corrupt.log" 2>&1; then
    echo 'APT unexpectedly downloaded corrupted package bytes' >&2
    exit 1
fi
grep -Ei 'Hash Sum mismatch|Hashes of expected file' "$work/corrupt.log" ||
    { cat "$work/corrupt.log" >&2; exit 1; }

publish new-snapshot
refresh
assert_candidate "$new_version"
assert_download "$new_version" "$work/new.deb" "$work/recovered-download"
echo 'Staged APT archive: rotation, expiry rejection, corruption rejection and verified recovery passed'
