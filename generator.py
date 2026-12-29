# generator.py
from jinja2 import Environment, FileSystemLoader
from pathlib import Path
from urllib.parse import urlsplit
import os

AVAILABLE_TEMPLATES = {
    "1": {"name": "Template 1 — Ledger", "folder": "template1"},
    "2": {"name": "Template 2 — Terminal", "folder": "template2"},
    "3": {"name": "Template 3 — Signal", "folder": "template3"},
    "4": {"name": "Template 4 — Dynamic", "folder": "template4"},
}

def choose_template():
    """Ask the user to pick a template interactively."""
    print("\nChoose a portfolio template:")
    for key, tmpl in AVAILABLE_TEMPLATES.items():
        print(f"  {key}. {tmpl['name']}")

    choice = input("Enter choice (1-4): ").strip()
    while choice not in AVAILABLE_TEMPLATES:
        choice = input("Invalid choice. Enter 1, 2, 3, or 4: ").strip()

    return AVAILABLE_TEMPLATES[choice]["folder"]

TEMPLATES = Path(__file__).resolve().parent / "templates"


def profile_url(value, domain):
    """Accept profile URLs with or without a scheme, or a bare handle."""
    value = (value or "").strip()
    if not value or any(c.isspace() for c in value):
        return ""
    if "/" not in value and "." not in value:
        prefix = "in/" if domain == "linkedin.com" else ""
        value = domain + "/" + prefix + value.lstrip("@")
    try:
        url = urlsplit(value if "://" in value else "https://" + value.lstrip("/"))
        host = url.hostname or ""
    except ValueError:
        return ""
    if url.scheme not in ("http", "https") or url.netloc.lower() != host:
        return ""
    if host != domain and not host.endswith("." + domain):
        return ""
    return url._replace(scheme="https").geturl()


def render_page(data, template_folder, *, preview=False):
    if template_folder not in {item["folder"] for item in AVAILABLE_TEMPLATES.values()}:
        raise ValueError("Unknown portfolio template")
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True,
                      trim_blocks=True, lstrip_blocks=True)
    env.filters["profile_url"] = profile_url
    css = "\n".join(path.read_text(encoding="utf-8") for path in
                    (TEMPLATES / "base.css", TEMPLATES / template_folder / "style.css"))
    template = env.get_template(f"{template_folder}/portfolio_template.html")
    html = template.render(**data, preview_css=css if preview else None)
    return html, css


def render_portfolio(data, template_folder, output_dir="output"):
    """Write the same standalone files for CLI and web downloads."""
    html, css = render_page(data, template_folder)
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "portfolio.html"
    output.write_text(html, encoding="utf-8")
    (folder / "style.css").write_text(css, encoding="utf-8")
    return os.path.join(output_dir, output.name)
