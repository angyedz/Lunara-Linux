# KDE X11 live preview

This experimental profile uses Ubuntu's Plasma 6.6 and KWin X11 packages, SDDM and the upstream Breeze Dark theme. It does not contain the final Lunara shell or Lunara UI. The base profile remains unchanged.

```sh
mkdir -p dist
sudo bash scripts/build-iso.sh desktop
python3 tests/desktop-preview.py dist/lunara-amd64.iso dist/preview
```

The preview auto-logs into the throwaway Casper user. A guest-side readiness check requires the X11 session, KWin and Plasma processes before QEMU's QMP screendump captures the framebuffer. Failed boots produce diagnostic logs and, when possible, a diagnostic screenshot, never a successful desktop artifact.

References: [Ubuntu X11 session](https://packages.ubuntu.com/resolute/amd64/plasma-session-x11), [SDDM](https://github.com/sddm/sddm), [QEMU QMP](https://qemu.eu/doc/8.2/interop/qemu-qmp-ref.html). X11 maintenance and hardware compatibility are not certified by this preview.
