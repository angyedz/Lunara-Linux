#!/usr/bin/env python3
"""Check installed-format Xcursor frames, aliases and the new arrow silhouette."""
from pathlib import Path
from struct import unpack_from
import sys

IMAGE = 0xfffd0002
SIZES = (24, 32, 48)
ROOT = Path(__file__).resolve().parents[1]


def verify_frame(data, offset, expected_size, hotspot, *, pointer=False):
    if offset + 36 > len(data):
        raise ValueError("truncated image header")
    header, kind, subtype, version, w, h, x, y, _delay = unpack_from("<9I", data, offset)
    expected_hotspot = tuple((p * expected_size + 16) // 32 for p in hotspot)
    if (header, kind, subtype, version, w, h, (x, y)) != (
        36, IMAGE, expected_size, 1, expected_size, expected_size, expected_hotspot
    ):
        raise ValueError(f"unexpected frame dimensions, hotspot or header at size {expected_size}")
    if offset + header + 4 * w * h > len(data):
        raise ValueError("truncated cursor pixels")
    if pointer:
        pixels = unpack_from(f"<{w*h}I", data, offset + header)
        transparent = dark = light = 0
        for pixel in pixels:
            alpha, r, g, b = (pixel >> 24), (pixel >> 16) & 255, (pixel >> 8) & 255, pixel & 255
            transparent += alpha == 0
            dark += alpha >= 240 and max(r, g, b) <= 35
            light += alpha >= 240 and min(r, g, b) >= 210
        if not (transparent > w * h // 3 and dark >= w * h // 25 and light >= w * h // 45):
            raise ValueError(f"arrow missing transparency, black fill or white outline at {expected_size}px")
        # Check the long left edge of the body, above the notch and stem.
        # Allow one pixel of antialiasing so this works at all three sizes.
        left = []
        for row in range(h * 3 // 10, h * 6 // 10):
            dark_x = [
                x for x, pixel in enumerate(pixels[row*w:(row+1)*w])
                if pixel >> 24 >= 240 and max((pixel >> 16) & 255, (pixel >> 8) & 255, pixel & 255) <= 35
            ]
            if dark_x:
                left.append(dark_x[0])
        if len(left) < h // 5 or max(left) - min(left) > 1:
            raise ValueError(f"arrow body does not have a vertical left edge at {expected_size}px")


def verify(theme):
    cursors = theme / "cursors"
    source = ROOT / "branding/cursors"
    for row in (source / "hotspots.txt").read_text().splitlines():
        name, x, y = row.split()
        path = cursors / name
        data = path.read_bytes()
        if len(data) < 52 or data[:4] != b"Xcur":
            raise ValueError(f"{name}: not a complete Xcursor file")
        header, version, frames = unpack_from("<3I", data, 4)
        if (header, version, frames) != (16, 0x10000, len(SIZES)):
            raise ValueError(f"{name}: unexpected cursor header")
        seen = set()
        for i in range(frames):
            kind, size, offset = unpack_from("<3I", data, header + i * 12)
            if kind != IMAGE or size not in SIZES or size in seen or offset < header + frames * 12:
                raise ValueError(f"{name}: invalid image table")
            seen.add(size)
            try:
                verify_frame(data, offset, size, (int(x), int(y)), pointer=name == "left_ptr")
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from exc
    for row in (source / "aliases.txt").read_text().splitlines():
        alias, target = row.split()
        path = cursors / alias
        if not path.is_symlink() or path.readlink() != Path(target) or not path.is_file():
            raise ValueError(f"{alias}: broken alias for {target}")


if __name__ == "__main__":
    try:
        verify(Path(sys.argv[1]))
    except (OSError, ValueError) as exc:
        sys.exit(f"Cursor build check: {exc}")
    print("Validated Lunara Xcursor frames at 24/32/48 px, hotspots, aliases and arrow contrast.")
