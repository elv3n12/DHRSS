"""Regression checks for the instructions that ship with each app."""
import unittest
from unittest.mock import patch

from installer import check_release_docs as docs


class ReleaseDocs(unittest.TestCase):
    tag = "v" + docs.read("VERSION").strip()

    def test_published_instructions_match_source(self):
        self.assertEqual(docs.check(self.tag), [])

    def test_reject_inconsistent_release(self):
        read = docs.read
        for path, old, bad in (
            ("docs/LINUX.md", self.tag, "v0.0.0"),
            ("site/index.html", docs.WIN, "wrong-name.zip"),
            ("site/index.html", "google-site-verification", "missing"),
            ("site/index.html", 'rel="canonical"', 'rel="other"'),
            ("site/index.html", "</head>", '<meta name="robots" content="NOINDEX"></head>'),
            ("site/sitemap.xml", docs.SITE, docs.SITE + "index.html"),
            ("site/sitemap.xml", "</urlset>", ""),
            ("README.md", "docs/COMPATIBILITE.md", "docs/missing.md"),
            ("docs/DEMARRAGE.txt", "Activate Service", "Start service"),
            ("bridge/mac_preferences.py", "Device name in Spotify", "Name"),
        ):
            with self.subTest(path=path):
                changed = read(path).replace(old, bad)
                with patch.object(docs, "read", lambda name: changed if name == path else read(name)):
                    errors = docs.check(self.tag)
                self.assertTrue(any(path in e for e in errors), errors)
