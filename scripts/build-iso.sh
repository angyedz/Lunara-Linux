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
case "$profile" in
    base) packages=$(paste -sd, config/packages.list); grub_config=config/grub.cfg ;;
    desktop) packages=$(cat config/packages.list config/desktop-packages.list | paste -sd,); grub_config=config/grub-desktop.cfg ;;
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

chroot "$root" dpkg-query -W -f='${binary:Package}\t${Version}\n' | sort > "$work/packages.tsv"
if grep -Eq '^(snapd|gnome-shell|ubuntu-desktop)(:amd64)?[[:space:]]' "$work/packages.tsv"; then
    echo "Unexpected desktop or snap package in base." >&2
    exit 1
fi
mksquashfs "$root" "$iso/casper/filesystem.squashfs" -noappend -comp zstd -processors 2 -e boot
grub-mkrescue -o "$work/lunara-amd64.iso" "$iso"
install -m644 "$work/lunara-amd64.iso" dist/lunara-amd64.iso
install -m644 "$work/packages.tsv" dist/packages.tsv
(cd dist && sha256sum lunara-amd64.iso > SHA256SUMS)
rm -rf --one-file-system "$work"
