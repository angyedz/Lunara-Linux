#!/usr/bin/env bash
# Isolated APT client; no sudo, no network sources, and no package installation.
set -euo pipefail
export LC_ALL=C
source_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
deb=$(realpath -e -- "${1:?Usage: bash scripts/test-staged-apt.sh PACKAGE.deb}")
tmp=$(mktemp -d)
cleanup() {
    for name in sign wrong; do
        if [[ -d "$tmp/$name" ]]; then
            gpgconf --homedir "$tmp/$name" --kill gpg-agent || true
        fi
    done
    rm -rf -- "$tmp"
}
trap cleanup EXIT
chmod 0755 "$tmp"
for name in sign wrong; do
    install -d -m0700 "$tmp/$name"
    gpg --no-options --homedir "$tmp/$name" --batch --pinentry-mode loopback --passphrase '' \
        --quick-generate-key "Lunara staging $name <test-$name@example.invalid>" ed25519 sign 1d
    fpr=$(gpg --no-options --homedir "$tmp/$name" --batch --with-colons --list-secret-keys |
        awk -F: '$1=="fpr" && !found {print $10; found=1}')
    gpg --no-options --homedir "$tmp/$name" --batch --export "$fpr" > "$tmp/$name.gpg"
    if [[ "$name" == sign ]]; then sign="$fpr"; fi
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
mkdir "$tmp/cache" "$tmp/lists" "$tmp/download"
printf 'Dir::Etc::Parts "/dev/null";\nDir::Etc::main "/dev/null";\n' > "$tmp/no-host-apt.conf"
export APT_CONFIG="$tmp/no-host-apt.conf"
opts=(-o "Dir::Etc::sourcelist=$tmp/lunara.list" -o Dir::Etc::sourceparts=-
      -o "Dir::State::status=$tmp/status" -o "Dir::State::lists=$tmp/lists"
      -o "Dir::Cache=$tmp/cache" -o APT::Update::Error-Mode=any)
printf 'deb [signed-by=%s] file:%s ./\n' "$tmp/wrong.gpg" "$tmp/repo" > "$tmp/lunara.list"
if apt-get "${opts[@]}" update > "$tmp/wrong.log" 2>&1; then
    cat "$tmp/wrong.log" >&2
    echo 'APT unexpectedly accepted the wrong signing key' >&2
    exit 1
fi
grep -Ei 'NO_PUBKEY|not signed|Missing key' "$tmp/wrong.log"
printf 'deb [signed-by=%s] file:%s ./\n' "$tmp/sign.gpg" "$tmp/repo" > "$tmp/lunara.list"
apt-get "${opts[@]}" update
version=$(dpkg-deb -f "$deb" Version)
(cd "$tmp/download"; apt-get "${opts[@]}" download "lunara-lpkg=$version")
shopt -s nullglob
downloaded=("$tmp/download/"*.deb)
test "${#downloaded[@]}" -eq 1
cmp "$deb" "${downloaded[0]}"
echo 'Staged APT archive: reproducible metadata, wrong key rejected, exact DEB downloaded'
