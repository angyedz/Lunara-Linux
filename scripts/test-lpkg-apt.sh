#!/usr/bin/env bash
# End-to-end test of the update path. All installs and keys stay in the container.
set -euo pipefail

src="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
engine=${CONTAINER_ENGINE:-docker}
image=${LUNARA_APT_TEST_IMAGE:-ubuntu:26.04}
if ! command -v "$engine" >/dev/null; then
    echo "$engine is required (or set CONTAINER_ENGINE=podman)." >&2
    exit 1
fi

"$engine" run --rm --interactive \
    --volume "$src:/src:ro" --workdir /src --env DEBIAN_FRONTEND=noninteractive \
    "$image" bash -se <<'CONTAINER'
set -euo pipefail
export LC_ALL=C
apt-get update
apt-get install -y --no-install-recommends apt-utils ca-certificates gnupg openssl python3 systemd

work="$(mktemp -d)"
chmod 0755 "$work" # APT's _apt user must be able to read the public archive and key.
export GNUPGHOME="$work/gnupg"
install -d -m0700 "$GNUPGHOME"
install -d -m0755 "$work/repo" "$work/lists"

publisher='Lunara CI archive <lunara-ci@example.invalid>'
stranger='Untrusted CI archive <unknown-ci@example.invalid>'
key() {
    gpg --batch --quiet --pinentry-mode loopback --passphrase '' \
        --quick-generate-key "$1" ed25519 sign 1d
}
key "$publisher"
key "$stranger"
gpg --batch --export "$publisher" > "$work/lunara-test.gpg"
chmod 0644 "$work/lunara-test.gpg"
test -s "$work/lunara-test.gpg"

# Use a dedicated test CA and an IP SAN; do not modify the container's
# system trust store or bypass either APT peer or host verification.
tls="$work/tls"
install -d -m0755 "$tls"
umask 077
for ca in trusted untrusted; do
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 -sha256 \
        -subj "/CN=Lunara CI $ca CA" \
        -addext 'basicConstraints=critical,CA:TRUE' \
        -addext 'keyUsage=critical,keyCertSign,cRLSign' \
        -keyout "$tls/$ca.key" -out "$tls/$ca.pem"
done
openssl req -new -newkey rsa:2048 -nodes -subj '/CN=Lunara CI loopback' \
    -keyout "$tls/server.key" -out "$tls/server.csr"
cat > "$tls/server.ext" <<'EXTENSIONS'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:127.0.0.1
EXTENSIONS
openssl x509 -req -days 1 -sha256 -in "$tls/server.csr" \
    -CA "$tls/trusted.pem" -CAkey "$tls/trusted.key" -CAcreateserial \
    -extfile "$tls/server.ext" -out "$tls/server.pem"
chmod 0644 "$tls/trusted.pem" "$tls/untrusted.pem"
umask 022

python3 - "$work/repo" "$tls/server.pem" "$tls/server.key" "$work/https.port" <<'PYHTTPS' &
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl
import sys

repo, cert, key, port_file = sys.argv[1:]
class AptArchiveHandler(SimpleHTTPRequestHandler):
    # APT can keep the TLS connection alive between metadata and package GETs.
    protocol_version = "HTTP/1.1"


handler = functools.partial(AptArchiveHandler, directory=repo)
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    ready = Path(port_file)
    tmp = ready.with_suffix(".tmp")
    tmp.write_text(f"{server.server_port}\n")
    tmp.replace(ready)
    server.serve_forever()
PYHTTPS
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true; wait "$server_pid" 2>/dev/null || true' EXIT
for attempt in {1..100}; do
    [[ -s "$work/https.port" ]] && break
    kill -0 "$server_pid" 2>/dev/null || break
    sleep 0.1
done
if [[ ! -s "$work/https.port" ]]; then
    echo 'The disposable HTTPS archive did not start' >&2
    exit 1
fi
printf 'deb [signed-by=%s] https://127.0.0.1:%s/ ./\n' \
    "$work/lunara-test.gpg" "$(cat "$work/https.port")" > "$work/lunara.list"
apt_opts=(
    -o "Dir::Etc::sourcelist=$work/lunara.list"
    -o Dir::Etc::sourceparts=-
    -o "Dir::State::lists=$work/lists"
    -o APT::Update::Error-Mode=any
    -o Acquire::Retries=0
    -o Acquire::https::Proxy::127.0.0.1=DIRECT
    -o "Acquire::https::127.0.0.1::CAInfo=$tls/trusted.pem"
)
apt_repo() { apt-get "${apt_opts[@]}" "$@"; }
refresh_archive() {
    # Never reuse a previous InRelease or rely on subsecond file mtimes.
    # This directory is private to the test's single APT source.
    rm -rf -- "$work/lists" && install -d -m0755 "$work/lists" || return
    apt_repo "$@" update
}

publish() {
    local version=$1 signer=$2
    # Keep one version visible per release. Do not include an old Release in
    # the hashes of the new one; build the metadata outside the archive.
    rm -f -- "$work/repo/"*.deb "$work/repo/Release" "$work/repo/InRelease"
    bash /src/scripts/build-lpkg-deb.sh "$work/repo/lunara-lpkg_${version}_all.deb" "$version"
    (
        cd "$work/repo"
        apt-ftparchive packages . > Packages
        apt-ftparchive -o 'APT::FTPArchive::Release::Origin=Lunara CI' \
            -o 'APT::FTPArchive::Release::Label=Lunara CI' release . > "$work/Release"
    )
    gpg --batch --yes --quiet --pinentry-mode loopback --passphrase '' \
        --local-user "$signer" --digest-algo SHA256 --clearsign \
        --output "$work/repo/InRelease" "$work/Release"
}

installed_version() {
    dpkg-query -W -f='${Version}' lunara-lpkg
}

base="$(cat /src/lpkg/deb-version)"
old="${base}+apttest1"
new="${base}+apttest2"
dpkg --compare-versions "$old" lt "$new"

publish "$old" "$publisher"
refresh_archive
apt_repo install -y --no-install-recommends "lunara-lpkg=$old"
test "$(installed_version)" = "$old"
dpkg-query -S /usr/bin/lpkg | grep -Fx 'lunara-lpkg: /usr/bin/lpkg'
lpkg --version

install -d /var/lib/lunara-runtime/apt-test
printf '%s\n' 'kept on upgrade' > /var/lib/lunara-runtime/apt-test/marker
publish "$new" "$stranger"
if refresh_archive > "$work/untrusted.log" 2>&1; then
    cat "$work/untrusted.log" >&2
    echo 'APT unexpectedly accepted the untrusted signer' >&2
    exit 1
fi
cat "$work/untrusted.log"
grep -Eiq 'missing key|no_pubkey|not signed|signatures couldn.t be verified' "$work/untrusted.log"
test "$(installed_version)" = "$old"

# Replace the bad signature with a valid signature over precisely the same
# Release metadata and verify the installed version, not just the candidate.
gpg --batch --yes --quiet --pinentry-mode loopback --passphrase '' \
    --local-user "$publisher" --digest-algo SHA256 --clearsign \
    --output "$work/repo/InRelease" "$work/Release"
if refresh_archive -o "Acquire::https::127.0.0.1::CAInfo=$tls/untrusted.pem" > "$work/tls-untrusted.log" 2>&1; then
    cat "$work/tls-untrusted.log" >&2
    echo 'APT unexpectedly accepted the untrusted HTTPS certificate' >&2
    exit 1
fi
cat "$work/tls-untrusted.log"
grep -Eiq 'certificate verif(y|ication) failed|certificate is not trusted|issuer is unknown|error in the certificate verification' "$work/tls-untrusted.log"
test "$(installed_version)" = "$old"

refresh_archive
apt_repo install -y --no-install-recommends --only-upgrade "lunara-lpkg=$new"
test "$(installed_version)" = "$new"
grep -Fx 'kept on upgrade' /var/lib/lunara-runtime/apt-test/marker
lpkg --version
printf 'Signed APT upgrade over HTTPS verified: %s -> %s\n' "$old" "$new"
CONTAINER
