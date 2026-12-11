#!/usr/bin/env bash
# Stage a local flat APT archive. No publishing or private key export.
set -euo pipefail
export LC_ALL=C
umask 022
if [[ $# != 4 ]]; then
    echo "Usage: SOURCE_DATE_EPOCH=SECONDS bash $0 PACKAGE.deb NEW_OUTPUT GPG_HOME SIGNING_FINGERPRINT" >&2
    exit 2
fi
: "${SOURCE_DATE_EPOCH:?Set the UTC release timestamp in seconds}"
[[ "$SOURCE_DATE_EPOCH" =~ ^[0-9]{1,10}$ ]] || { echo 'Invalid SOURCE_DATE_EPOCH' >&2; exit 2; }
[[ "$4" =~ ^([[:xdigit:]]{40}|[[:xdigit:]]{64})$ ]] || { echo 'Use a full OpenPGP fingerprint' >&2; exit 2; }
deb=$(realpath -e -- "$1")
[[ -f "$deb" && ! -e "$2" && ! -L "$2" ]] || { echo 'Expected a Debian file and an unused output path' >&2; exit 2; }
out=$(realpath -m -- "$2")
gpg_home=$(realpath -e -- "$3")
[[ -d "$gpg_home" ]] || { echo 'Expected an existing GPG home' >&2; exit 2; }
[[ $(dpkg-deb -f "$deb" Package) == lunara-lpkg && $(dpkg-deb -f "$deb" Architecture) == all ]] ||
    { echo 'Expected lunara-lpkg (all)' >&2; exit 2; }
version=$(dpkg-deb -f "$deb" Version)
dpkg --validate-version "$version"
epoch=0
[[ "$version" != *:* ]] || epoch=${version%%:*}
stage=$(mktemp -d -- "$(dirname -- "$out")/.lunara-apt.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
install -Dm644 -- "$deb" "$stage/pool/$epoch/lunara-lpkg_${version#*:}_all.deb"
(
    cd -- "$stage"
    dpkg-scanpackages --hash sha256 pool > Packages
    test -s Packages
    gzip -n -9 -c Packages > Packages.gz
    python3 - "$SOURCE_DATE_EPOCH" > Release <<'PY'
import hashlib
from email.utils import formatdate
from pathlib import Path
import sys

epoch = int(sys.argv[1])
print('Origin: Lunara\nLabel: Lunara\nArchitectures: amd64 all')
print('Date:', formatdate(epoch, usegmt=True))
print('Valid-Until:', formatdate(epoch + 7 * 86400, usegmt=True))
for algorithm in ('sha256', 'sha512'):
    print(algorithm.upper() + ':')
    for path in (Path('Packages'), Path('Packages.gz')):
        data = path.read_bytes()
        digest = hashlib.new(algorithm, data).hexdigest()
        print(f' {digest} {len(data)} {path.name}')
PY
)
gpg=(gpg --no-options --homedir "$gpg_home" --batch --local-user "$4" --digest-algo SHA256)
"${gpg[@]}" --output "$stage/InRelease" --clearsign "$stage/Release"
"${gpg[@]}" --output "$stage/Release.gpg" --armor --detach-sign "$stage/Release"
chmod 0755 "$stage"
mv -T --no-clobber -- "$stage" "$out"
[[ ! -e "$stage" ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Staged Lunara APT archive: %s\n' "$out"
