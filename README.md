# Lunara Linux

Lunara is an early-stage desktop Linux distribution based on Ubuntu 26.04 LTS (Resolute), targeting amd64. It prioritizes a clean base system, stability and a coherent native desktop experience.

## Development status

The first milestone is a console-only live image. The desktop, installer and production release are not implemented yet.

## Build

On an amd64 Ubuntu 24.04 or 26.04 build host:

```sh
sudo apt-get update
sudo apt-get install mmdebstrap ubuntu-keyring squashfs-tools xorriso grub-common grub-pc-bin grub-efi-amd64-bin mtools qemu-system-x86 ovmf make python3
make iso
make test
```

The build requires root for bootstrapping the root filesystem. Output is written to `dist/`: ISO, SHA-256 checksum and installed package manifest. Builds use signed Ubuntu repositories and can change as upstream updates are published.

GitHub Actions runs the build and boot checks. Development images are not installers and do not support Secure Boot at this stage.

See [architecture](docs/architecture.md) for design and implementation boundaries.
