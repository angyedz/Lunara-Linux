#!/usr/bin/env bash
# Isolated APT client; no sudo, no network sources, and no package installation.
set -euo pipefail
export LC_ALL=C
source_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
deb=$(realpath -e -- "${1:?Usage: bash scripts/test-staged-apt.sh PACKAGE.deb}")
tmp=$(mktemp -d)
cleanup() {
    for name in sign ubuntu; do
        if [[ -d "$tmp/$name" ]]; then
            gpgconf --homedir "$tmp/$name" --kill gpg-agent || true
        fi
    done
    rm -rf -- "$tmp"
}
trap cleanup EXIT
chmod 0755 "$tmp"
for name in sign ubuntu; do
    install -d -m0700 "$tmp/$name"
    gpg --no-options --homedir "$tmp/$name" --batch --pinentry-mode loopback --passphrase '' \
        --quick-generate-key "Lunara staging $name <test-$name@example.invalid>" ed25519 sign 1d
    fpr=$(gpg --no-options --homedir "$tmp/$name" --batch --with-colons --list-secret-keys |
        awk -F: '$1=="fpr" && !found {print $10; found=1}')
    gpg --no-options --homedir "$tmp/$name" --batch --export "$fpr" > "$tmp/$name.gpg"
    if [[ "$name" == sign ]]; then sign="$fpr"; else ubuntu="$fpr"; fi
done
export SOURCE_DATE_EPOCH
SOURCE_DATE_EPOCH=$(date +%s)
for repo in repo repeat; do
    bash "$source_root/scripts/stage-lpkg-apt.sh" "$deb" "$tmp/$repo" "$tmp/sign" "$sign"
done
for file in Packages Packages.gz Release; do cmp "$tmp/repo/$file" "$tmp/repeat/$file"; done
if bash "$source_root/scripts/stage-lpkg-apt.sh" "$deb" "$tmp/repo" "$tmp/sign" "$sign"; then
    echo 'Staging unexpectedly accepted an existing output' >&2
    exit 1
fi
gpgv --keyring "$tmp/sign.gpg" "$tmp/repo/InRelease"
gpgv --keyring "$tmp/sign.gpg" "$tmp/repo/Release.gpg" "$tmp/repo/Release"

touch "$tmp/status"
mkdir "$tmp/cache" "$tmp/lists" "$tmp/download" "$tmp/sources" "$tmp/preferences.d"
: > "$tmp/lunara.pref"
printf 'Dir::Etc::Parts "/dev/null";\nDir::Etc::main "/dev/null";\n' > "$tmp/no-host-apt.conf"
export APT_CONFIG="$tmp/no-host-apt.conf"
opts=(-o Dir::Etc::sourcelist=/dev/null -o "Dir::Etc::sourceparts=$tmp/sources"
      -o "Dir::Etc::preferences=$tmp/lunara.pref" -o "Dir::Etc::preferencesparts=$tmp/preferences.d"
      -o "Dir::State::status=$tmp/status" -o "Dir::State::lists=$tmp/lists"
      -o "Dir::Cache=$tmp/cache" -o APT::Update::Error-Mode=any)
source_entry() {
    local archive=$1 public_key=$2
    printf 'Types: deb\nURIs: file:%s\nSuites: ./\nSigned-By: %s\n' \
        "$archive" "$public_key"
}
source_entry "$tmp/repo" "$tmp/ubuntu.gpg" > "$tmp/sources/lunara.sources"
if apt-get "${opts[@]}" update > "$tmp/wrong.log" 2>&1; then
    cat "$tmp/wrong.log" >&2
    echo 'APT unexpectedly accepted the wrong signing key' >&2
    exit 1
fi
grep -Ei 'NO_PUBKEY|not signed|Missing key' "$tmp/wrong.log"
source_entry "$tmp/repo" "$tmp/sign.gpg" > "$tmp/sources/lunara.sources"
apt-get "${opts[@]}" update
version=$(dpkg-deb -f "$deb" Version)
(cd "$tmp/download"; apt-get "${opts[@]}" download "lunara-lpkg=$version")
shopt -s nullglob
downloaded=("$tmp/download/"*.deb)
test "${#downloaded[@]}" -eq 1
cmp "$deb" "${downloaded[0]}"
echo 'Staged APT archive: reproducible metadata, wrong key rejected, exact DEB downloaded'

# Add two locally generated, empty Bash packages to separately signed test
# sources. The higher Lunara version would win without isolation. These
# stand-ins exercise policy without depending on an Ubuntu mirror or changing
# packages on the runner; no package is installed or executed.
build_fixture() {
    local out=$1 version=$2
    mkdir -p "$tmp/fixture/DEBIAN"
    cat > "$tmp/fixture/DEBIAN/control" <<CONTROL
Package: bash
Version: $version
Architecture: all
Maintainer: Test Fixture <ci@example.invalid>
Description: Empty package for isolated APT policy testing
CONTROL
    dpkg-deb --root-owner-group --build "$tmp/fixture" "$out"
}
write_fixture_metadata() {
    local dir=$1 origin=$2 key_home=$3 fingerprint=$4
    (
        cd -- "$dir"
        dpkg-scanpackages --hash sha256 pool > Packages
        gzip -n -9 -c Packages > Packages.gz
        python3 - "$origin" "$SOURCE_DATE_EPOCH" > Release <<'PYRELEASE'
import hashlib
from email.utils import formatdate
from pathlib import Path
import sys

print(f"Origin: {sys.argv[1]}")
print(f"Label: {sys.argv[1]}")
print("Date:", formatdate(int(sys.argv[2]), usegmt=True))
print("SHA256:")
for filename in ("Packages", "Packages.gz"):
    data = Path(filename).read_bytes()
    print(f" {hashlib.sha256(data).hexdigest()} {len(data)} {filename}")
PYRELEASE
        # The old detached signature no longer describes the fixture index.
        rm -f -- Release.gpg
        gpg --no-options --homedir "$key_home" --batch --yes --local-user "$fingerprint" \
            --digest-algo SHA256 --output InRelease --clearsign Release
    )
}
mkdir -p "$tmp/ubuntu-repo/pool"
build_fixture "$tmp/ubuntu-repo/pool/bash_1.0-1_all.deb" 1.0-1
build_fixture "$tmp/repo/pool/bash_99.0-1_all.deb" 99.0-1
write_fixture_metadata "$tmp/ubuntu-repo" Ubuntu "$tmp/ubuntu" "$ubuntu"
write_fixture_metadata "$tmp/repo" Lunara "$tmp/sign" "$sign"
source_entry "$tmp/ubuntu-repo" "$tmp/ubuntu.gpg" > "$tmp/sources/ubuntu.sources"
rm -rf -- "$tmp/lists"
mkdir "$tmp/lists"
apt-get "${opts[@]}" update
candidate() { apt-cache "${opts[@]}" policy "$1" | awk '/Candidate:/ {print $2}'; }
test "$(candidate bash)" = 99.0-1

cat > "$tmp/lunara.pref" <<'PREFERENCES'
Package: lunara-lpkg
Pin: release o=Lunara
Pin-Priority: 500

Package: *
Pin: release o=Lunara
Pin-Priority: -1
PREFERENCES

apt-cache "${opts[@]}" policy bash lunara-lpkg
test "$(candidate bash)" = 1.0-1
test "$(candidate lunara-lpkg)" = "$version"
mkdir "$tmp/selected"
(cd "$tmp/selected"; apt-get "${opts[@]}" download bash lunara-lpkg)
bash_selected=("$tmp/selected/"bash_*.deb)
lunara_selected=("$tmp/selected/"lunara-lpkg_*.deb)
test "${#bash_selected[@]}" -eq 1
test "${#lunara_selected[@]}" -eq 1
cmp "${bash_selected[0]}" "$tmp/ubuntu-repo/pool/bash_1.0-1_all.deb"
cmp "${lunara_selected[0]}" "$deb"
echo 'Deb822 source isolation: Ubuntu provides bash; Lunara provides only the allowed package'
