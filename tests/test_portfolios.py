import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from generator import AVAILABLE_TEMPLATES, render_page, render_portfolio


class PortfolioTests(unittest.TestCase):
    def test_preview_matches_download(self):
        sample = Path(__file__).resolve().parents[1] / "web" / "sample.json"
        data = json.loads(sample.read_text(encoding="utf-8"))
        for theme in AVAILABLE_TEMPLATES.values():
            folder = theme["folder"]
            with self.subTest(folder=folder), TemporaryDirectory() as tmp:
                output = Path(render_portfolio(data, folder, tmp))
                html = output.read_text(encoding="utf-8")
                css = (output.parent / "style.css").read_text(encoding="utf-8")
                preview, _ = render_page(data, folder, preview=True)
                self.assertEqual(html.split("<body")[1], preview.split("<body")[1])
                self.assertIn(css, preview)
                self.assertEqual(html.count("<section "), 5)
                for target in re.findall('href="#([^"]+)"', html):
                    self.assertIn(f'id="{target}"', html)

    def test_partial_resume_and_escaping(self):
        data = {"name": "<test>", "education": [{"degree": "B.Tech"}],
                "contact": {"github": "https://github.com/example",
                            "linkedin": "linkedin.com/in/example"}}
        for theme in AVAILABLE_TEMPLATES.values():
            with self.subTest(folder=theme["folder"]):
                html, _ = render_page(data, theme["folder"])
                self.assertIn("&lt;test&gt;", html)
                self.assertNotIn("<test>", html)
                self.assertIn('href="https://github.com/example"', html)
                self.assertIn('href="https://linkedin.com/in/example"', html)
                self.assertNotIn("#projects", html)
                self.assertIn("B.Tech", html)
                self.assertNotIn("Open to opportunities", html)
                html, _ = render_page({"name": "A" * 200}, theme["folder"])
                self.assertNotIn("<nav", html)
                self.assertNotIn("<address", html)
                self.assertIn("A" * 200, html)
