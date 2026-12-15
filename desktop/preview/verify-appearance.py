#!/usr/bin/python3
"""CI-only read-back of Plasma's actual session appearance notifications."""
import subprocess
import time
from pathlib import Path


BUS_NAME = "org.freedesktop.portal.Desktop"
OBJECT = "/org/freedesktop/portal/desktop"
INTERFACE = "org.freedesktop.portal.Settings"
NAMESPACE = "org.freedesktop.appearance"
KEY = "color-scheme"
LIGHT = 2
DARK = 1


def wait(check, deadline, pump=lambda: None):
    error = ""
    while time.monotonic() < deadline:
        pump()
        try:
            if check():
                return
        except RuntimeError as err:
            error = str(err)
        time.sleep(0.1)
    raise RuntimeError(f"appearance preferences did not converge: {error}")


def verify(read, signals, gtk, apply, pump, timeout=12, light="LunaraLight"):
    wait(lambda: read() == DARK, time.monotonic() + timeout, pump)
    restored = False
    try:
        for scheme, expected, expected_gtk in (
            (light, LIGHT, "prefer-light"), ("LunaraDark", DARK, "prefer-dark")
        ):
            pump()
            signals.clear()
            apply(scheme)
            wait(lambda: expected in signals and read() == expected and gtk() == expected_gtk,
                 time.monotonic() + timeout, pump)
            restored = expected == DARK
    finally:
        # Restore the preview's default if a step failed after the light switch.
        if not restored:
            apply("LunaraDark")


def main():
    if Path("/sys/class/dmi/id/product_name").read_text().strip() != "Lunara CI Preview":
        raise RuntimeError("appearance probe runs only on the explicit preview VM")
    from gi.repository import Gio, GLib

    session = Gio.bus_get_sync(Gio.BusType.SESSION)
    pending = []
    context = GLib.MainContext.default()

    def changed(_conn, _sender, _path, _interface, _member, parameters):
        namespace, key, value = parameters.unpack()
        if namespace == NAMESPACE and key == KEY:
            pending.append(value)

    session.signal_subscribe(
        BUS_NAME, INTERFACE, "SettingChanged", OBJECT, NAMESPACE,
        Gio.DBusSignalFlags.NONE, changed)
    session.flush_sync(None)

    def pump():
        while context.pending():
            context.iteration(False)

    def read():
        try:
            # Settings v2 returns a single variant with the uint32 preference.
            response = session.call_sync(
                BUS_NAME, OBJECT, INTERFACE, "ReadOne",
                GLib.Variant("(ss)", (NAMESPACE, KEY)), GLib.VariantType.new("(v)"),
                Gio.DBusCallFlags.NONE, 2000, None)
        except GLib.Error as err:
            raise RuntimeError(str(err)) from err
        return response.unpack()[0]

    settings = Gio.Settings.new("org.gnome.desktop.interface")
    def apply(scheme):
        subprocess.run(["plasma-apply-colorscheme", scheme], timeout=12, check=True)

    def gtk():
        return settings.get_string("color-scheme")

    # The brand's light palette is optional when replaying this change on the
    # development branch without the separate visual asset. Breeze is upstream.
    light = ("LunaraLight" if Path("/usr/share/color-schemes/LunaraLight.colors").is_file()
             else "BreezeLight")
    verify(read, pending, gtk, apply, pump, light=light)
    print("LUNARA_APPEARANCE_PORTAL_OK dark->light->dark GTK and portal signals")


if __name__ == "__main__":
    main()
