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
from web.main import THEMES, app, calls, tickets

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
        calls.clear()
        tickets.clear()

    def draft(self, filename, data, theme):
        page = self.client.post("/generate", files={"resume": (filename, data)}, data={"template": theme})
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers["cache-control"], "no-store")
        ticket = re.search(r'id="ticket" value="([^"]+)"', page.text)
        self.ticket = ticket[1] if ticket else ""
        self.assertEqual('id="parse-choice"' in page.text, bool(os.getenv("GROQ_API_KEY")))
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
        response = self.client.post("/suggest", json={"ticket": self.ticket, "consent": True, "excerpt": "SQL mira@example.com",
                                                      "providers": ["groq", "gemini"]})
        self.assertEqual(response.json()["provider"], "gemini")
        self.assertEqual(response.json()["content"]["skills"], ["SQL"])
        for call in post.call_args_list:
            self.assertEqual(call.kwargs["json"]["messages"][1]["content"], "SQL [hidden]")

    def test_no_cloud_keys(self):
        with patch("providers.httpx.post") as post:
            response = self.client.post("/suggest", json={"ticket": "x"*32, "consent": True, "excerpt": "SQL", "providers": ["groq"]})
            self.assertEqual(response.json(), {"provider": None, "content": {}})
            post.assert_not_called()

    def primary(self):
        self.draft("resume.txt", SAMPLE.encode(), "signal")
        return {"ticket": self.ticket, "consent": True, "primary": True,
                "providers": ["groq"], "excerpt": "Skills: SQL, Python\nEngineer | Studio\nme@example.com"}

    @patch.dict(os.environ, KEYS)
    @patch("providers.httpx.post")
    def test_primary_validates_and_masks(self, post):
        body = self.primary()
        post.assert_not_called()
        post.return_value = completion(Content(
            skills=["SQL", "Python", "Rust"], summary="Promoted twice",
            experience=[{"title": "Engineer", "company": "Studio"}],
            projects=[{"title": "Unsupported"}]).model_dump())
        result = self.client.post("/suggest", json=body).json()
        self.assertEqual(result["provider"], "groq")
        self.assertEqual(result["content"]["skills"], ["SQL", "Python"])
        self.assertEqual(result["content"]["experience"][0]["title"], "Engineer")
        self.assertFalse(result["content"]["summary"])
        self.assertFalse(result["content"]["projects"])
        self.assertNotIn("contact", result["content"])
        sent = post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertNotIn("me@example.com", sent)
        self.assertNotIn("Mira", sent)
        self.assertIn("groq.com", post.call_args.args[0])

    @patch.dict(os.environ, KEYS)
    @patch("providers.httpx.post")
    def test_consent_and_limits(self, post):
        body = self.primary()
        for changes in ({"ticket": "z"*32}, {"consent": False}, {"providers": ["groq", "gemini"]}):
            self.assertIn(self.client.post("/suggest", json={**body, **changes}).status_code, (403, 422))
        post.assert_not_called()
        post.side_effect = httpx.ReadTimeout("offline")
        for _ in range(3):
            response = self.client.post("/suggest", json=body)
            self.assertIsNone(response.json()["provider"])
        self.assertEqual(self.client.post("/suggest", json=body).status_code, 403)
        self.assertEqual(post.call_count, 3)
        self.assertEqual(self.client.post("/download", json={
            "template": "signal", "profile": parse_local(SAMPLE).model_dump()}).status_code, 200)

    def test_unusual_headings(self):
        text = "Casey Doe\nAnalyst\ncasey@example.org\nThings I made\nBuilt maps in Python."
        excerpt = cloud_excerpt(text, parse_local(text))
        self.assertIn("Built maps in Python", excerpt)
        self.assertNotIn("Casey", excerpt)
        self.assertNotIn("@", excerpt)

    def test_research_heading_and_descriptive_project_titles(self):
        text = ("Jordan Example\nExperience\nAnalyst | Libraries | 2023 - Present\n"
                "- Reduced reporting time.\nResearch & Projects\n"
                "Book Trends — Tracked borrowing patterns across 12 branches.\n"
                "Tree Atlas: A guide to city trees.\nTechnologies: TypeScript")
        profile = parse_local(text)
        self.assertEqual(len(profile.experience), 1)
        self.assertEqual(profile.experience[0].description, "Reduced reporting time.")
        self.assertEqual([p.title for p in profile.projects], ["Book Trends", "Tree Atlas"])
        self.assertEqual(profile.projects[1].description, "A guide to city trees.")
        self.assertEqual(profile.projects[1].technologies, ["TypeScript"])

    @patch.dict(os.environ, KEYS)
    @patch("providers.httpx.post")
    def test_groq_bullets_and_joined_titles(self, post):
        post.return_value = completion(Content(
            projects=[{"title": "Tree Atlas: A guide to city trees"}],
            experience=[{"title": "Developer", "description": "- Improved map labels, fixed navigation."}]
        ).model_dump())
        body = self.primary()
        body["excerpt"] = SAMPLE
        result = self.client.post("/suggest", json=body).json()["content"]
        self.assertEqual(result["projects"][0]["title"], "Tree Atlas")
        self.assertEqual(result["projects"][0]["description"], "A guide to city trees")
        self.assertEqual(result["experience"][0]["description"], "Improved map labels, fixed navigation.")

    @patch.dict(os.environ, KEYS)
    @patch("providers.httpx.post")
    def test_ticket_bound_to_session_and_daily_limit(self, post):
        body = self.primary()
        self.assertEqual(TestClient(app).post("/suggest", json=body).status_code, 403)
        with patch("web.main.DAILY_LIMIT", 0):
            self.assertEqual(self.client.post("/suggest", json=body).status_code, 429)
        post.assert_not_called()
