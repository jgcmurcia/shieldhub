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
        for x in ('wake', 'autoWake', 'fit', 'fullFit', 'exitFullscreen', 'theater', 'display', 'directCanvas', 'privacyToggle', 'delegateForm', 'reclaimControl', 'viewerList', 'auditEvent', 'auditOutcome', 'auditList', 'auditMore', 'auditRefresh', 'totpStatus', 'totpManage', 'totpConfirm', 'totpRecovery', 'passwordCode'):
            self.assertIn(x, parser.ids)
        self.assertIn('audioHint',parser.ids)
        self.assertIn('<option value="off" selected>Solo TV</option>',html)
        self.assertLess(html.index('src="/audio.js"'),html.index('src="/app.js"'))
        self.assertIn('data-fit="contain"', html)
        self.assertIn('<option selected value="1080-60">', html)
        version = (root / 'VERSION').read_text().strip()
        self.assertRegex(version, r'\A[0-9]+\.[0-9]+\.[0-9]+(?:-(?:alpha|beta|rc)\.[1-9][0-9]*)?\Z')
        self.assertIn(f'Versión <b>{version}</b>', html)

    def test_release_identity(self):
        root = Path(__file__).resolve().parents[1]
        version = (root / 'VERSION').read_text().strip()
        self.assertIn(f'    image: shieldhub:{version}\n', (root / 'compose.yaml').read_text())
        if '-' not in version:
            html = (root / 'web/index.html').read_text()
            self.assertNotRegex(html, r'\b(?:ALPHA|BETA|RC)\b')
