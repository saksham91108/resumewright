import io
import json
import os
import re
import unittest
import zipfile
from unittest.mock import patch

import httpx
from docx import Document
from fastapi.testclient import TestClient

from benchmark import FIXTURES
from local_parser import cloud_excerpt, parse_local
from providers import suggest
from resume_profile import Content
from web.main import THEMES, app

SAMPLE = (FIXTURES / "engineer.txt").read_text(encoding="utf-8")
KEYS = {"GROQ_API_KEY": "test-groq", "GEMINI_API_KEY": "test-gemini"}


def completion(data):
    return httpx.Response(200, request=httpx.Request("POST", "https://example.org"),
                          json={"choices": [{"message": {"content": json.dumps(data)}}]})


class LocalTests(unittest.TestCase):
    def test_fixtures(self):
        for name in ("engineer", "student"):
            text = (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")
            expected = Content.model_validate_json((FIXTURES / f"{name}.json").read_bytes())
            self.assertEqual(parse_local(text).model_dump(exclude={"name", "contact"}),
                             expected.model_dump())

    def test_private_fields(self):
        text = SAMPLE + "\nReferences\nContact me at 123 Main Street"
        draft = parse_local(text)
        self.assertEqual(draft.contact.phone, "+91 98765 43210")
        excerpt = cloud_excerpt(text, draft)
        for value in (draft.name, *draft.contact.model_dump().values(), "123 Main Street"):
            self.assertNotIn(value, excerpt)
        self.assertIn("Tree Atlas", excerpt)


@patch.dict(os.environ, KEYS)
class ProviderTests(unittest.TestCase):
    @patch("providers.httpx.post")
    def test_opt_in_only(self, post):
        post.return_value = completion(Content(skills=["SQL"]).model_dump())
        self.assertEqual(suggest("SQL", []), (None, None))
        post.assert_not_called()
        name, _ = suggest("SQL hello@example.org +91 99999 88888 https://github.com/test", ["gemini"])
        self.assertEqual(name, "gemini")
        post.assert_called_once()
        self.assertIn("googleapis.com", post.call_args.args[0])
        sent = post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertEqual(sent, "SQL [hidden] [hidden] [hidden]")

    @patch("providers.httpx.post")
    def test_fallback(self, post):
        for error in (httpx.ReadTimeout("timeout"), completion({"invalid": True}),
                      completion(Content().model_dump()), httpx.Response(429, request=httpx.Request("POST", "https://example.org"))):
            post.reset_mock()
            post.side_effect = [error, completion(Content(skills=["Python"]).model_dump())]
            name, content = suggest("Python", ["gemini", "groq"])
            self.assertEqual((name, content.skills), ("gemini", ["Python"]))
            self.assertIn("groq.com", post.call_args_list[0].args[0])

    @patch("providers.httpx.post")
    def test_all_fail(self, post):
        post.side_effect = httpx.ReadTimeout("timeout")
        self.assertEqual(suggest("SQL", ["groq"]), (None, None))
        post.assert_called_once()


@patch.dict(os.environ, {"GROQ_API_KEY": "", "GEMINI_API_KEY": ""})
class WebTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def draft(self, filename, data, theme):
        page = self.client.post("/generate", files={"resume": (filename, data)}, data={"template": theme})
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers["cache-control"], "no-store")
        match = re.search(r'id="draft">(.+?)</script>', page.text, re.S)
        return json.loads(match[1])

    @patch("providers.httpx.post")
    def test_keyless_review_and_zip(self, post):
        for theme in THEMES:
            draft = self.draft("demo.txt", SAMPLE.encode(), theme)
            self.assertEqual(draft["name"], "Mira Shah")
            draft.update(name="Reviewed <Name>", contact={"github": draft["contact"]["github"]})
            payload = {"profile": draft, "template": theme}
            preview = self.client.post("/render", json=payload)
            self.assertEqual(preview.status_code, 200)
            result = self.client.post("/download", json=payload)
            with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
                self.assertEqual(sorted(archive.namelist()), ["portfolio.html", "style.css"])
                html = archive.read("portfolio.html").decode()
                self.assertIn("Reviewed &lt;Name&gt;", html)
                self.assertIn("https://github.com/mira", html)
                self.assertNotIn("mira@example.com", html)
                self.assertNotIn("98765", html)
                self.assertEqual(html.split("<body")[1], preview.text.split("<body")[1])
        post.assert_not_called()

    def test_docx(self):
        doc = Document()
        for line in SAMPLE.splitlines():
            doc.add_paragraph(line)
        buffer = io.BytesIO()
        doc.save(buffer)
        self.assertEqual(self.draft("demo.docx", buffer.getvalue(), "signal")["name"], "Mira Shah")

    def test_invalid(self):
        self.assertEqual(self.client.post("/generate", files={"resume": ("bad.txt", b"x")}).status_code, 400)
        for profile in ({"skills": "Python"}, {"name": " "}, {"name": "Lee", "contact": {"other": 1}}):
            self.assertEqual(self.client.post("/download", json={"profile": profile, "template": "ledger"}).status_code, 422)

    @patch.dict(os.environ, KEYS)
    @patch("providers.httpx.post")
    def test_review_precedes_cloud(self, post):
        self.draft("resume.txt", SAMPLE.encode(), "dynamic")
        post.assert_not_called()
        post.side_effect = [httpx.ReadTimeout("test"), completion(Content(skills=["SQL"]).model_dump())]
        response = self.client.post("/suggest", json={"excerpt": "SQL mira@example.com",
                                                      "providers": ["groq", "gemini"]})
        self.assertEqual(response.json()["provider"], "gemini")
        self.assertEqual(response.json()["content"]["skills"], ["SQL"])
        for call in post.call_args_list:
            self.assertEqual(call.kwargs["json"]["messages"][1]["content"], "SQL [hidden]")

    def test_no_cloud_keys(self):
        with patch("providers.httpx.post") as post:
            response = self.client.post("/suggest", json={"excerpt": "SQL", "providers": ["groq"]})
            self.assertEqual(response.json(), {"provider": None, "content": {}})
            post.assert_not_called()
