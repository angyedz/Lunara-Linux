"""Regression tests for the QEMU preview's panel retry predicate."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw, UnidentifiedImageError


spec = importlib.util.spec_from_file_location(
    "desktop_preview", Path(__file__).with_name("desktop-preview.py")
)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


class DesktopPanelTests(unittest.TestCase):
    def test_wallpaper_can_be_retried_until_panel_is_visible(self):
        with tempfile.TemporaryDirectory() as work:
            wallpaper = Path(work) / "wallpaper.png"
            frame = Path(work) / "frame.png"
            image = Image.new("RGB", (160, 90), "blue")
            image.save(wallpaper)
            image.save(frame)
            self.assertIs(preview.panel_is_rendered(frame, wallpaper), False)

            ImageDraw.Draw(image).rectangle((50, 80, 110, 89), fill="white")
            image.save(frame)
            self.assertIs(preview.panel_is_rendered(frame, wallpaper), True)

    def test_invalid_frame_is_an_error_not_a_retry(self):
        with tempfile.TemporaryDirectory() as work:
            wallpaper = Path(work) / "wallpaper.png"
            frame = Path(work) / "frame.png"
            Image.new("RGB", (160, 90), "blue").save(wallpaper)
            frame.write_text("invalid image")
            with self.assertRaises(UnidentifiedImageError):
                preview.panel_is_rendered(frame, wallpaper)


if __name__ == "__main__":
    unittest.main()
