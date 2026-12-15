#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo"
if [[ $EUID -ne 0 || $(dpkg --print-architecture) != amd64 ]]; then
    echo "Build requires root on an amd64 Debian/Ubuntu host." >&2
    exit 1
fi

mkdir -p build dist
work=$(mktemp -d "$repo/build/iso.XXXXXXXX")
trap 'echo "Build failed; working directory retained: $work" >&2' ERR
root="$work/rootfs"
iso="$work/iso"
suite=resolute
profile="${1:-base}"
destination=dist
image=lunara-amd64.iso
case "$profile" in
    base) packages=$(paste -sd, config/packages.list); grub_config=config/grub.cfg ;;
    desktop) packages=$(cat config/packages.list config/desktop-packages.list config/live-setup-packages.list | paste -sd,); grub_config=config/grub-desktop.cfg ;;
    installer-preflight)
        packages=$(paste -sd, config/packages.list)
        grub_config=installer/preflight/grub.cfg
        destination=dist/installer-preflight
        image=lunara-installer-preflight-amd64.iso
        ;;
    installer-admission)
        packages=$(cat config/packages.list config/desktop-packages.list | paste -sd,)
        grub_config=installer/admission/grub.cfg
        destination=dist/installer-admission
        image=lunara-installer-admission-amd64.iso
        : "${SOURCE_DATE_EPOCH:?Set the build timestamp for the installer payload}"
        ;;
    *) echo "Unknown build profile: $profile" >&2; exit 2 ;;
esac
export LUNARA_PROFILE="$profile"
keyring=/usr/share/keyrings/ubuntu-archive-keyring.gpg

# Let mmdebstrap manage package installation, mounts and cleanup.
export LUNARA_REPO="$repo"
export LUNARA_LPKG_DEB="$work/lunara-lpkg.deb"
bash "$repo/scripts/build-lpkg-deb.sh" "$LUNARA_LPKG_DEB"
mmdebstrap --mode=root --variant=apt --architectures=amd64 \
    --aptopt='APT::Install-Recommends "false"' \
    --aptopt='APT::Update::Error-Mode "any"' \
    --include="$packages" \
    --customize-hook='bash "$LUNARA_REPO/scripts/configure-rootfs.sh" "$1"' \
    "$suite" "$root" \
    "deb [signed-by=$keyring] http://archive.ubuntu.com/ubuntu $suite main restricted universe multiverse" \
    "deb [signed-by=$keyring] http://archive.ubuntu.com/ubuntu $suite-updates main restricted universe multiverse" \
    "deb [signed-by=$keyring] http://security.ubuntu.com/ubuntu $suite-security main restricted universe multiverse"

# Verify that the kernel and initramfs were produced by the package hooks.
mapfile -t kernels < <(find "$root/boot" -maxdepth 1 -type f -name 'vmlinuz-*' | sort -V)
if (( ${#kernels[@]} != 1 )); then
    echo "Expected exactly one installed kernel." >&2
    exit 1
fi
kernel="${kernels[0]}"
initrd="$root/boot/initrd.img-${kernel##*/vmlinuz-}"
test -s "$initrd"
install -Dm644 "$kernel" "$iso/casper/vmlinuz"
install -Dm644 "$initrd" "$iso/casper/initrd"
install -Dm644 "$grub_config" "$iso/boot/grub/grub.cfg"
mkdir -p "$iso/.disk"
printf 'Lunara Linux development image\n' > "$iso/.disk/info"

chroot "$root" dpkg-query -W -f='${db:Status-Status}\t${binary:Package}\t${Version}\n' |
    awk -F '\t' '$1 == "installed" { print $2 "\t" $3 }' |
    LC_ALL=C sort > "$work/packages.tsv"
test -s "$work/packages.tsv"
if grep -Eq '^(snapd|gnome-shell|ubuntu-desktop)(:amd64)?[[:space:]]' "$work/packages.tsv"; then
    echo "Unexpected desktop or snap package in base." >&2
    exit 1
fi
if [[ "$profile" == desktop ]]; then
    python3 "$repo/scripts/build-package-notices.py" "$root" "$work/package-notices.tar.gz" \
        --package-list "$work/packages.tsv"
fi
if [[ "$profile" == installer-admission ]]; then
    # Stage the installed tree before attaching any fixture-only admission files.
    python3 "$repo/scripts/stage-installer-payload.py" --require-desktop "$root" "$iso/lunara-installer"
    install -Dm644 "$repo/scripts/lunara-installer-preflight.py" "$root/usr/lib/lunara/lunara-installer-preflight.py"
    install -Dm644 "$repo/scripts/lunara-installer-write-gate.py" "$root/usr/lib/lunara/lunara-installer-write-gate.py"
    install -Dm755 "$repo/installer/admission/run" "$root/usr/lib/lunara/installer-admission-run"
    install -Dm644 "$repo/installer/admission/admission.service" "$root/etc/systemd/system/lunara-installer-admission.service"
    systemctl --root="$root" enable lunara-installer-admission.service
fi
mksquashfs "$root" "$iso/casper/filesystem.squashfs" -noappend -comp zstd -processors 2 -e boot
grub-mkrescue -o "$work/$image" "$iso"
mkdir -p "$destination"
install -m644 "$work/$image" "$destination/$image"
install -m644 "$work/packages.tsv" "$destination/packages.tsv"
if [[ "$profile" == desktop ]]; then
    install -m644 "$work/package-notices.tar.gz" "$destination/package-notices.tar.gz"
fi
if [[ "$profile" == installer-admission ]]; then
    install -m644 "$iso/lunara-installer/manifest.json" "$destination/payload-manifest.json"
fi
(cd "$destination" && sha256sum "$image" > SHA256SUMS)
rm -rf --one-file-system "$work"
