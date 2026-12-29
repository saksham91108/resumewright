import io
import json
import os
import secrets
import sys
import tempfile
import time
import zipfile
from collections import OrderedDict, deque
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError as SchemaError

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent))

from extractor import ExtractionError, extract_text
from generator import render_page
from local_parser import cloud_excerpt, parse_local
from providers import configured, suggest
from resume_profile import Profile
from validator import ValidationError, validate_and_clean

app = FastAPI(title="ResumeWright")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
pages = Jinja2Templates(directory=BASE / "templates")
THEMES = {"ledger": "template1", "terminal": "template2", "signal": "template3", "dynamic": "template4"}
MAX_BYTES = 10 * 1024 * 1024
NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


@app.exception_handler(RequestValidationError)
async def invalid_payload(request, exc):
    return JSONResponse({"detail": "Check your fields and shorten unusually long entries."},
                        status_code=422, headers=NO_STORE)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return pages.TemplateResponse(request=request, name="index.html", context={"error": None})


@app.get("/preview/{slug}", response_class=HTMLResponse)
def preview(slug: str):
    if slug not in THEMES:
        raise HTTPException(404, "Unknown template")
    sample = json.loads((BASE / "sample.json").read_text(encoding="utf-8"))
    return HTMLResponse(render_page(sample, THEMES[slug], preview=True)[0])


@app.post("/generate", response_class=HTMLResponse)
def generate(request: Request, resume: UploadFile = File(...), template: str = Form("ledger")):
    def error(message):
        return pages.TemplateResponse(request=request, name="index.html", context={"error": message},
                                      status_code=400, headers=NO_STORE)

    ext = Path(resume.filename or "").suffix.lower()
    if template not in THEMES or ext not in (".pdf", ".docx", ".txt"):
        return error("Select a template and upload a PDF, DOCX or TXT file.")
    contents = resume.file.read(MAX_BYTES + 1)
    if len(contents) > MAX_BYTES:
        return error("Choose a file no larger than 10 MiB.")
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ("input" + ext)
            path.write_bytes(contents)
            text = validate_and_clean(extract_text(str(path)))
    except ValidationError as exc:
        return error(str(exc))
    except (ExtractionError, OSError):
        return error("Could not read this document. Try a text-based PDF, DOCX or TXT file.")
    if len(text) > 100000:
        return error("Please shorten the résumé to 100,000 characters or fewer.")
    try:
        draft = parse_local(text)
    except SchemaError:
        # Keep the original text available for manual entry even for unusual layouts.
        draft = Profile()
    available = configured()
    client = request.cookies.get("rw_session", "")
    if len(client) != 43 or not client.isascii():
        client = secrets.token_urlsafe(32)
    response = pages.TemplateResponse(request=request, name="result.html", headers=NO_STORE, context={
        "draft": draft.model_dump(), "source": text, "template": template, "themes": THEMES,
        "excerpt": cloud_excerpt(text, draft), "providers": available,
        "ticket": issue_ticket(client) if available else "",
    })
    if available:
        response.set_cookie("rw_session", client, max_age=3600, httponly=True,
                            secure=request.url.scheme == "https" or bool(os.getenv("RENDER")),
                            samesite="strict")
    return response


class Assistance(BaseModel):
    ticket: str = Field(min_length=32, max_length=64)
    consent: Literal[True]
    primary: bool = False
    excerpt: str = Field(min_length=1, max_length=12000)
    providers: list[Literal["groq", "gemini"]] = Field(min_length=1, max_length=2)


# Bound calls per worker even when clients share a provider key.
calls = deque()
lock = Lock()
tickets = OrderedDict()


# Count provider attempts, including fallback, against a rolling worker budget.
daily = deque()
sessions = OrderedDict()
slots = BoundedSemaphore(2)
DAILY_LIMIT = max(0, int(os.getenv("AI_DAILY_LIMIT", "80")))


def issue_ticket(client):
    """Short-lived request allowance. No document or profile is stored."""
    token = secrets.token_urlsafe(32)
    with lock:
        if len(tickets) >= 1024:
            tickets.popitem(last=False)
        tickets[token] = (time.monotonic() + 1800, 3, client)
    return token


@app.post("/suggest")
def suggestions(payload: Assistance, request: Request):
    selected = set(payload.providers).intersection(configured())
    if not selected:
        return JSONResponse({"provider": None, "content": {}}, headers=NO_STORE)
    with lock:
        now = time.monotonic()
        expires, remaining, client = tickets.get(payload.ticket, (0, 0, None))
        if expires <= now or not remaining or client != request.cookies.get("rw_session"):
            raise HTTPException(403, "AI access expired. Continue editing or upload again.")
        if payload.primary and payload.providers != ["groq"]:
            raise HTTPException(422, "Select Groq for the first draft.")
        while calls and calls[0] < now - 60:
            calls.popleft()
        if len(calls) >= 6:
            raise HTTPException(429, "AI is busy. Keep editing or try again in a minute.")
        while daily and daily[0] <= now - 86400:
            daily.popleft()
        recent = sessions.get(client, deque())
        while recent and recent[0] <= now - 3600:
            recent.popleft()
        if len(recent) >= 10 or len(daily) + len(selected) > DAILY_LIMIT:
            raise HTTPException(429, "AI allowance reached. Local editing and downloads still work.")
        if not slots.acquire(blocking=False):
            raise HTTPException(429, "AI is busy. Try again shortly or continue locally.")
        tickets[payload.ticket] = (expires, remaining - 1, client)
        calls.append(now)
        daily.extend([now] * len(selected))
        recent.append(now)
        sessions[client] = recent
        sessions.move_to_end(client)
        if len(sessions) > 1024:
            sessions.popitem(last=False)
    try:
        provider, content = suggest(payload.excerpt, payload.providers, primary=payload.primary)
    finally:
        slots.release()
    return JSONResponse({"provider": provider, "content": content.model_dump() if content else {}},
                        headers=NO_STORE)


class Export(BaseModel):
    template: Literal["ledger", "terminal", "signal", "dynamic"]
    profile: Profile


@app.post("/render", response_class=HTMLResponse)
def render(payload: Export):
    return export(payload, preview=True)


@app.post("/download")
def download(payload: Export):
    return export(payload, preview=False)


def export(payload, preview):
    if not payload.profile.name:
        raise HTTPException(422, "Enter a display name before exporting.")
    html, css = render_page(payload.profile.model_dump(), THEMES[payload.template], preview=preview)
    if preview:
        return HTMLResponse(html, headers=NO_STORE)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("portfolio.html", html)
        archive.writestr("style.css", css)
    return Response(buffer.getvalue(), media_type="application/zip", headers={
        **NO_STORE, "Content-Disposition": 'attachment; filename="portfolio.zip"'})
