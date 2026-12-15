# Lunara Linux

Lunara is an early-stage desktop Linux distribution based on Ubuntu 26.04 LTS (Resolute), targeting amd64. It prioritizes a clean base system, stability and a coherent native desktop experience.

## Development status

Console and KDE X11 desktop preview images exist. The installer and production release are not implemented yet. Lunara uses a normal Ubuntu package base and the optional Lunara Module Runtime (LMR) for independent system extensions. See [lpkg and LMR](lpkg/README.md).

## Build

On an amd64 Ubuntu 24.04 or 26.04 build host:

```sh
sudo apt-get update
sudo apt-get install mmdebstrap ubuntu-keyring squashfs-tools xorriso grub-common grub-pc-bin grub-efi-amd64-bin mtools qemu-system-x86 ovmf make python3
make iso
make test
```

The build requires root for bootstrapping the root filesystem. Output is written to `dist/`: ISO, SHA-256 checksum and installed package manifest. Builds use signed Ubuntu repositories and can change as upstream updates are published.

GitHub Actions runs the build and separate BIOS/UEFI boot checks. Only images that pass both checks are uploaded as `lunara-amd64`; a failed boot check may produce a clearly named `lunara-amd64-unverified` artifact for debugging. QEMU serial logs are streamed to the job and saved in `dist/`. If `dist/` was created by an older root-only build, make it writable by your build user before running tests. Development images are not installers and do not support Secure Boot at this stage.

Lunara currently uses the Ubuntu `linux-image-generic` package, not a Lunara kernel. Hardware support and minimum memory for installation are not yet qualified. See the [release quality gates](docs/release-quality-gates.md) for what we must verify before calling an image installable.

See [architecture](docs/architecture.md) for design and implementation boundaries and the [development roadmap](docs/roadmap.md) for release milestones.
