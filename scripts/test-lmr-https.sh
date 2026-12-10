#!/usr/bin/env bash
# Real HTTPS and systemd integration; this script requires a throwaway runner.
set -euo pipefail

make_tls_fixture() {
    local dir=$1
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 -sha256 \
        -subj '/CN=Lunara CI temporary CA' \
        -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' \
        -addext 'keyUsage=critical,keyCertSign,cRLSign' \
        -addext 'subjectKeyIdentifier=hash' \
        -keyout "$dir/ca.key" -out "$dir/ca.pem"
    openssl req -new -newkey rsa:2048 -nodes -sha256 -subj '/CN=127.0.0.1' \
        -keyout "$dir/server.key" -out "$dir/server.req"
    cat > "$dir/server.ext" <<'EXT'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:127.0.0.1
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid,issuer
EXT
    openssl x509 -req -in "$dir/server.req" -CA "$dir/ca.pem" -CAkey "$dir/ca.key" \
        -CAcreateserial -days 1 -sha256 -extfile "$dir/server.ext" -out "$dir/server.pem"
    openssl verify -purpose sslserver -verify_ip 127.0.0.1 -CAfile "$dir/ca.pem" "$dir/server.pem"
    rm -- "$dir/ca.key" "$dir/ca.srl" "$dir/server.req" "$dir/server.ext"
}

if [[ ${1:-} == --check-tls-fixture ]]; then
    work=$(mktemp -d)
    trap 'rm -rf -- "$work"' EXIT
    make_tls_fixture "$work"
    exit
fi
if [[ ${1:-} != --disposable-runner || $EUID -ne 0 || $(ps -p 1 -o comm=) != systemd ]]; then
    echo "Usage: sudo bash scripts/test-lmr-https.sh --disposable-runner (requires real systemd PID 1 and installed lunara-lpkg)" >&2
    exit 2
fi
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."
dpkg-query -S /usr/bin/lpkg | grep -Fx 'lunara-lpkg: /usr/bin/lpkg'
[[ "$(dpkg-query -W -f='${db:Status-Status}' lunara-lpkg)" == installed ]]
for file in /usr/lib/systemd/system/lunara-module-ota.service \
        /usr/lib/systemd/system/lunara-module-isolated@.service; do
    test -f "$file"
done

module=runtime-ota-ci-demo
module_unit=lunara-module-isolated@${module}.service
ota_unit=lunara-module-ota.service
config=/etc/lunara/module-ota
dropin=/run/systemd/system/$ota_unit.d
bundle_dir=/var/lib/lunara/modules/$module
previous_dir=/var/lib/lunara/modules/.previous-$module
state=/var/lib/lunara-runtime/$module
private_state=/var/lib/private/lunara-runtime/$module
for path in "$config" "$dropin" "/etc/systemd/system/$ota_unit.d" \
        "$bundle_dir" "$previous_dir" "$state" "$private_state"; do
    if [[ -e "$path" || -L "$path" ]]; then
        echo "Refusing to overwrite pre-existing $path" >&2
        exit 2
    fi
done
if systemctl is-active --quiet lunara-module-ota.timer "$ota_unit" "$module_unit"; then
    echo "Refusing to run alongside existing active OTA or demo units" >&2
    exit 2
fi

work=$(mktemp -d /run/lunara-ota-https-ci.XXXXXXXX)
created_parent=false
installed=false
server_pid=
cleanup() {
    local result=$?
    trap - EXIT
    set +e
    if (( result != 0 )); then
        journalctl --no-pager -n 40 -u "$ota_unit" -u "$module_unit" >&2
        [[ ! -f "$work/server.err" ]] || cat "$work/server.err" >&2
        [[ ! -f "$work/requests.log" ]] || cat "$work/requests.log" >&2
    fi
    systemctl stop "$ota_unit" >/dev/null 2>&1
    if $installed; then
        systemctl stop "$module_unit" >/dev/null 2>&1
        /usr/bin/lpkg module remove "$module" >/dev/null
        rm -rf -- "$state" "$private_state"
    fi
    if [[ -n "$server_pid" ]]; then
        kill "$server_pid" 2>/dev/null
        wait "$server_pid" 2>/dev/null
    fi
    rm -rf -- "$config" "$dropin" "$work"
    if $created_parent; then
        rmdir /etc/lunara 2>/dev/null
    fi
    systemctl daemon-reload
    systemctl reset-failed "$ota_unit" "$module_unit" >/dev/null 2>&1
    exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
umask 077

make_tls_fixture "$work"
openssl genpkey -algorithm ED25519 -out "$work/publisher.key"
openssl pkey -in "$work/publisher.key" -pubout -out "$work/publisher.pem"
cp -R lpkg/examples/runtime-demo "$work/demo"
python3 - "$work/demo/module.json" "$module" <<'PY'
import json
from pathlib import Path
import sys
path = Path(sys.argv[1])
manifest = json.loads(path.read_text())
assert manifest["version"] == "1.0.0"
manifest["id"] = sys.argv[2]
path.write_text(json.dumps(manifest))
PY
python3 lpkg/build-module.py "$work/demo" "$work/demo-1.lmod"
/usr/bin/lpkg module install "$work/demo-1.lmod" --trust-code
installed=true
namei -l -- "$bundle_dir/module.json" "$bundle_dir/bin/worker"
cp -- "$work/demo/bin/worker" "$work/worker-1"
python3 - "$work/demo/module.json" <<'PY'
import json
from pathlib import Path
import sys
path = Path(sys.argv[1])
manifest = json.loads(path.read_text())
manifest["version"] = "2.0.0"
path.write_text(json.dumps(manifest))
PY
printf '\n# Built from the in-tree worker for the second CI version.\n' >> "$work/demo/bin/worker"
python3 lpkg/build-module.py "$work/demo" "$work/demo-2.lmod"
python3 lpkg/publish-ota.py --key "$work/publisher.key" --output "$work/snapshot" "$work/demo-2.lmod"
rm -- "$work/publisher.key"

# An ephemeral loopback socket, serving only the signed snapshot, not the keys.
python3 - "$work" > "$work/requests.log" 2> "$work/server.err" <<'PY' &
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import ssl
import sys

work = Path(sys.argv[1])
os.chdir(work / "snapshot")

class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        print(self.path, flush=True)
        super().do_GET()

    def log_message(self, fmt, *args):
        pass

server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(work / "snapshot")))
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(work / "server.pem", work / "server.key")
server.socket = context.wrap_socket(server.socket, server_side=True)
(work / "port").write_text(str(server.server_port) + "\n")
server.serve_forever()
PY
server_pid=$!
for _ in {1..100}; do
    [[ -s "$work/port" ]] && break
    kill -0 "$server_pid"
    sleep 0.1
done
read -r port < "$work/port"
[[ "$port" =~ ^[0-9]+$ ]]
if [[ ! -d /etc/lunara ]]; then
    install -d -m755 /etc/lunara
    created_parent=true
fi
install -d -m755 "$config" "$dropin"
install -m644 "$work/publisher.pem" "$config/publisher.pem"
printf 'https://127.0.0.1:%s\n' "$port" > "$config/origin"
printf '# Demo initially not enrolled\n' > "$config/allowed-modules"
cat > "$dropin/90-lunara-ci-tls.conf" <<UNIT
[Service]
Environment=SSL_CERT_FILE=$work/ca.pem
UnsetEnvironment=HTTPS_PROXY HTTP_PROXY ALL_PROXY https_proxy http_proxy all_proxy
UNIT
systemctl daemon-reload
test "$(systemctl show -p LoadState --value "$ota_unit")" = loaded

assert_version() {
    /usr/bin/lpkg module inspect "$module" | python3 -c \
        'import json,sys; assert json.load(sys.stdin)["version"] == sys.argv[1]' "$1"
}

# No enrollment, no request, no upgrade.
systemctl start "$ota_unit"
assert_version 1.0.0
test ! -s "$work/requests.log"

# Require a fresh write by the actual DynamicUser on each launch.
lpkg=/usr/bin/lpkg
start_and_verify_worker() {
    local since
    since=$(date +%s%N)
    "$lpkg" module start "$module"
    for _ in {1..100}; do
        if [[ -s "$state/ready" ]] && python3 -c             'import os,sys; assert os.stat(sys.argv[1]).st_mtime_ns >= int(sys.argv[2])'             "$state/ready" "$since" 2>/dev/null; then
            systemctl is-active --quiet "$module_unit"
            grep -Eq '^uid=[1-9][0-9]*$' "$state/ready"
            return
        fi
        sleep 0.1
    done
    echo "Demo worker did not write its ready marker" >&2
    return 1
}
start_and_verify_worker
inode=$(stat -Lc '%d:%i' "$state/ready")
printf '%s\n' 'module data retained' > "$state/persistence-test"
cp -- "$state/persistence-test" "$work/data.before"
printf '%s\n' "$module" > "$config/allowed-modules"

# It may fetch the signed catalog, but a running module must not be updated.
systemctl start "$ota_unit"
assert_version 1.0.0
grep -qx /index.json "$work/requests.log"
grep -qx /index.sig "$work/requests.log"
if grep -q '^/bundles/' "$work/requests.log"; then
    echo "OTA unexpectedly fetched a bundle while the module was running" >&2
    exit 1
fi
"$lpkg" module stop "$module"

# Do not let a real but tampered signed catalog replace this instance's code.
cp -- "$work/snapshot/index.json" "$work/index.original"
printf ' ' >> "$work/snapshot/index.json"
if systemctl start "$ota_unit"; then
    echo "OTA unexpectedly accepted a tampered signed catalog" >&2
    exit 1
fi
test "$(systemctl show -p Result --value "$ota_unit")" = exit-code
journalctl -u "$ota_unit" --no-pager -n 25 | grep -F 'OTA catalog signature verification failed'
assert_version 1.0.0
test ! -e "$previous_dir"
mv -- "$work/index.original" "$work/snapshot/index.json"

# Real HTTPS, pinned signed catalog, package-owned executable and service.
systemctl reset-failed "$ota_unit"
systemctl start "$ota_unit"
assert_version 2.0.0
"$lpkg" module history "$module" | grep -Fx 'previous 1.0.0'
grep -Eq '^/bundles/[0-9a-f]{64}\.lmod$' "$work/requests.log"
cmp "$work/demo/bin/worker" "$bundle_dir/bin/worker"
cmp "$work/data.before" "$state/persistence-test"
test "$(stat -Lc '%d:%i' "$state/ready")" = "$inode"
start_and_verify_worker
test "$(stat -Lc '%d:%i' "$state/ready")" = "$inode"
"$lpkg" module stop "$module"

"$lpkg" module rollback "$module"
assert_version 1.0.0
cmp "$work/worker-1" "$bundle_dir/bin/worker"
cmp "$work/data.before" "$state/persistence-test"
test "$(stat -Lc '%d:%i' "$state/ready")" = "$inode"
start_and_verify_worker
test "$(stat -Lc '%d:%i' "$state/ready")" = "$inode"
"$lpkg" module stop "$module"
before=$(grep -c '^/bundles/' "$work/requests.log")
systemctl start "$ota_unit"
assert_version 1.0.0
test "$(grep -c '^/bundles/' "$work/requests.log")" = "$before"
printf '%s\n' 'Real HTTPS/systemd LMR OTA, signature rejection, rollback, and persistent state passed.'
