# KDE X11 live preview
Build Settings on Ubuntu 26.04 (`cmake -S desktop/settings -B build/settings -G Ninja -DBUILD_TESTING=OFF && cmake --build build/settings`), generate `build/branding/wallpaper.png` with rsvg-convert, then `mkdir -p dist && sudo bash scripts/build-iso.sh desktop`. The CI captures real QEMU framebuffer images of the branded Plasma desktop and running Lunara Settings. Native KDE uses Breeze window decorations and our matching color and icon scheme. No final custom shell yet.

The Lunara Plasma Style overrides panel and popup background FrameSVGs, with opaque fallbacks for X11. The global theme sets the color scheme, native Breeze decoration, icon theme and font. The preview configures a full-width bottom panel using Plasma's scripting API; it retains existing widgets rather than deleting the panel. Lunara UI is used in the Settings app. KDE's native widgets are still KDE widgets, not a fork or a custom QStyle.\n
Panel refinement: 40-pixel panel, compact icon tasks, existing KDE tray and calendar, and original 22-pixel status icons for supported sound, network, battery and notification states. Uncovered icon names use Breeze. This is native widget configuration, not a replacement tray; exact rendering depends on which icons the installed applets request.

Experimental Lunara Clock uses the system time and Qt calendar with animated hover. Aurorae window decorations and Xcursor assets are original. KWin's existing compositing effects are configured rather than replaced; reduced-motion controls remain available. Visual and interaction validation is still required on actual hardware.\n
Recovery after identical wallpaper-only captures: temporarily use the last known working native Breeze decoration, panel layout and digital clock, keeping experimental Aurorae and Lunara Clock assets installed but inactive. QEMU must now verify a mapped bottom dock, a foreground Settings window belonging to the launched PID, and meaningful framebuffer changes. Session logs are collected on success and failure.\n
## Integrated desktop preview

The desktop image bundles the tested Settings, Task Manager and Update applications with one shared Lunara UI snapshot (5ba2546). The default wallpaper is the original 4K Penumbra SVG; Plasma uses a 44 px floating panel, a graphite and periwinkle palette, and pinned applications. Native Breeze decoration and the stock clock remain active for reliability. Ordinary live boots do not open screenshot-test windows. CI marks its QEMU guest via SMBIOS and verifies the visible windows of all three applications. A successful desktop boot publishes `lunara-desktop-amd64` with ISO, checksum and package manifest. This is a live development image, not an installer; the desktop CI boot is BIOS only.

## Adaptive Penumbra chrome and menus

Lunara Dark and Lunara Light define the actual native window, view,
selection, tooltip and active/inactive title-bar colors. KWin retains its
Breeze decoration engine for snapping, system menus and resize hit-testing,
with a smaller border, outlined Close, an explicit window menu button and
softer shadows. Applications using the native KDE Qt style inherit these
palettes; own-drawn title bars are not replaced.

Plasma's own popups share a rounded opaque menu surface with a one-pixel
edge, using palette-driven KSvg roles. Lunara input fields have a separate
native-control-based menu with keyboard access (Shift+F10 or Menu), and
respect read-only text. Third-party menus that use their own toolkit design
retain that behavior. The preview captures real KWin and Lunara menus in
QEMU, rather than screenshots of mockups.
