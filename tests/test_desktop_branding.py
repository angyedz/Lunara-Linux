"""Protect the palette shared by native KDE and the shipped Lunara Qt apps."""
from configparser import ConfigParser
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


def luminance(rgb):
    return sum(weight * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
               for weight, v in zip((.2126, .7152, .0722), (v / 255 for v in rgb)))


def contrast(a, b):
    dark, light = sorted(map(luminance, (a, b)))
    return (light + .05) / (dark + .05)


class DesktopBrandingTest(unittest.TestCase):
    def setUp(self):
        colors = ROOT / 'branding/LunaraDark.colors'
        self.scheme = ConfigParser()
        self.scheme.read(colors, encoding='utf-8')
        self.assertEqual(colors.read_bytes(),
                         (ROOT / 'branding/plasma/desktoptheme/lunara/colors').read_bytes())
        qml = (ROOT / 'desktop/ui/qml/Lunara/UI/Theme.qml').read_text(encoding='utf-8')
        self.tokens = {name: bytes.fromhex(dark) for name, dark in re.findall(
            r'property color (\w+): dark \? "#([0-9a-f]{6})"', qml)}

    def test_native_and_qml_core_colors_match(self):
        for token, group, setting in (
            ('window', 'Window', 'BackgroundNormal'),
            ('surface', 'Button', 'BackgroundNormal'),
            ('field', 'View', 'BackgroundNormal'),
            ('text', 'Window', 'ForegroundNormal'),
            ('secondaryText', 'Window', 'ForegroundInactive'),
            ('accent', 'Selection', 'BackgroundNormal'),
            ('onAccent', 'Selection', 'ForegroundNormal'),
        ):
            with self.subTest(token=token):
                self.assertEqual(tuple(self.tokens[token]),
                                 tuple(map(int, self.scheme[f'Colors:{group}'][setting].split(','))))

    def test_primary_secondary_and_selected_text_have_contrast(self):
        for fg, bg in (('text', 'window'), ('text', 'surface'),
                       ('secondaryText', 'surface'), ('secondaryText', 'selectedSurface'),
                       ('onAccent', 'accent'), ('accent', 'field')):
            with self.subTest(foreground=fg, background=bg):
                self.assertGreaterEqual(contrast(self.tokens[fg], self.tokens[bg]), 4.5)

    def test_default_wallpaper_is_self_contained_4k(self):
        image = ElementTree.parse(ROOT / 'branding/wallpaper.svg').getroot()
        self.assertEqual((image.get('width'), image.get('height')), ('3840', '2160'))
        self.assertFalse(any(key.endswith('href') for element in image.iter()
                             for key in element.attrib))
