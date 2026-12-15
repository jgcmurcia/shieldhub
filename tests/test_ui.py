import unittest
from pathlib import Path
from html.parser import HTMLParser

class IDs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])

class UI(unittest.TestCase):
    def test_layout_controls(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / 'web/index.html').read_text()
        parser = IDs()
        parser.feed(html)
        self.assertEqual(len(parser.ids), len(set(parser.ids)))
        for x in ('wake', 'autoWake', 'fit', 'fullFit', 'exitFullscreen', 'theater', 'display', 'directCanvas'):
            self.assertIn(x, parser.ids)
        self.assertIn('data-fit="contain"', html)
        self.assertIn('<option selected value="1080-60">', html)
        version = (root / 'VERSION').read_text().strip()
        parts = version.split('.')
        self.assertEqual(len(parts), 3)
        self.assertTrue(all(p.isascii() and p.isdecimal() for p in parts))
        self.assertIn(f'Versión <b>{version}</b>', html)
