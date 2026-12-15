"""Protect palettes shared by KDE, Plasma SVG assets and the Lunara Qt apps."""
from configparser import ConfigParser
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
PLASMA = ROOT / 'branding/plasma/desktoptheme/lunara'


def luminance(rgb):
    return sum(weight * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
               for weight, v in zip((.2126, .7152, .0722), (v / 255 for v in rgb)))


def contrast(a, b):
    dark, light = sorted(map(luminance, (a, b)))
    return (light + .05) / (dark + .05)


def rgb(config, section, key):
    return tuple(map(int, config[section][key].split(',')))


class DesktopBrandingTest(unittest.TestCase):
    def setUp(self):
        self.schemes = [ConfigParser() for _ in range(2)]
        for parser, name in zip(self.schemes, ('Dark', 'Light')):
            parser.read(ROOT / f'branding/Lunara{name}.colors', encoding='utf-8')
        qml = (ROOT / 'desktop/ui/qml/Lunara/UI/Theme.qml').read_text(encoding='utf-8')
        self.tokens = [{}, {}]
        for name, dark, light in re.findall(
                r'property color (\w+): dark \? "#([0-9a-f]{6})" : "#([0-9a-f]{6})"', qml):
            self.tokens[0][name], self.tokens[1][name] = bytes.fromhex(dark), bytes.fromhex(light)

    def test_native_and_qml_core_colors_match(self):
        for scheme, colors in zip(self.schemes, self.tokens):
            for token, group, setting in (
                ('window', 'Window', 'BackgroundNormal'),
                ('surface', 'Button', 'BackgroundNormal'),
                ('field', 'View', 'BackgroundNormal'),
                ('text', 'Window', 'ForegroundNormal'),
                ('secondaryText', 'Window', 'ForegroundInactive'),
                ('accent', 'Selection', 'BackgroundNormal'),
                ('onAccent', 'Selection', 'ForegroundNormal'),
            ):
                with self.subTest(scheme=scheme['General']['Name'], token=token):
                    self.assertEqual(tuple(colors[token]), rgb(scheme, f'Colors:{group}', setting))

    def test_text_selection_and_both_caption_states_have_contrast(self):
        for scheme, colors in zip(self.schemes, self.tokens):
            for fg, bg in (('text', 'window'), ('text', 'surface'),
                           ('secondaryText', 'surface'), ('secondaryText', 'selectedSurface'),
                           ('onAccent', 'accent'), ('accent', 'field')):
                self.assertGreaterEqual(contrast(colors[fg], colors[bg]), 4.5, (scheme['General']['Name'], fg, bg))
            for state in ('active', 'inactive'):
                self.assertGreaterEqual(contrast(rgb(scheme, 'WM', state+'Foreground'),
                                                 rgb(scheme, 'WM', state+'Background')), 4.5)
            self.assertNotEqual(rgb(scheme, 'WM', 'activeBackground'), rgb(scheme, 'WM', 'inactiveBackground'))

    def test_no_static_dark_palette_masks_system_preference(self):
        self.assertFalse((PLASMA / 'colors').exists())
        self.assertIn('FallbackTheme=default', (PLASMA / 'plasmarc').read_text())
        for path in PLASMA.rglob('*.svg'):
            with self.subTest(path=path):
                svg = ElementTree.parse(path).getroot()
                elements = {node.get('id'): node for node in svg.iter() if node.get('id')}
                self.assertIn('current-color-scheme', elements)
                self.assertEqual(elements['center'].get('class'), 'ColorScheme-Background')
                self.assertEqual(elements['center'].get('fill'), 'currentColor')

    def test_plasma_actual_menu_asset_uses_an_opaque_color_role_and_border(self):
        frame = ElementTree.parse(PLASMA / 'solid/widgets/tooltip.svg').getroot()
        tiles = {node.get('id'): node for node in frame.iter() if node.get('id')}
        self.assertEqual(tiles['center'].get('opacity'), '1')
        for side in ('top', 'left', 'bottom', 'right', 'topleft', 'topright', 'bottomleft', 'bottomright'):
            self.assertTrue(any(node.get('class') == 'ColorScheme-Text' for node in tiles[side]))

    def test_default_wallpaper_is_self_contained_4k(self):
        image = ElementTree.parse(ROOT / 'branding/wallpaper.svg').getroot()
        self.assertEqual((image.get('width'), image.get('height')), ('3840', '2160'))
        self.assertFalse(any(key.endswith('href') for element in image.iter()
                             for key in element.attrib))
