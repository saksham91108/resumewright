"""Conservative line-based parsing. Preserve source text separately for review."""
import re

from resume_profile import Profile

HEADINGS = {
    "summary": "summary|professional summary|career objective|objective|about|about me|profile|personal profile",
    "skills": "skills|technical skills|key skills|technologies|core competencies|skills and tools",
    "education": "education|academic qualifications|educational qualifications|academic background",
    "experience": "experience|work experience|professional experience|employment history|internships|work history|industry experience|internship experience|employment|relevant experience",
    "projects": "projects|personal projects|selected projects|academic projects|key projects|research and projects|research projects|projects and research|project experience|notable projects|side projects|project work",
    "achievements": "achievements|awards|certifications|certificates|honors|honours|honors and awards|awards and honors|certifications and awards|awards and achievements",
    "private": "contact|contact information|personal details|references|personal information|declaration",
}
ALIASES = {label: key for key, labels in HEADINGS.items() for label in labels.split("|")}
EMAIL = re.compile(r"[\w.+%-]{1,128}@[\w.-]+\.\w+")
PHONE = re.compile(r"(?<!\w)(?:\+?\d[(). \t-]*){8,14}\d(?!\w)")
URL = re.compile(r"(?:https?://|www\.|(?:[\w-]+\.)?(?:github|linkedin)\.com/)\S+", re.I)
PRIVATE = re.compile(r"^(?:address|location|dob|date of birth|nationality|gender|passport|mobile|phone|email|name|city|pin code|aadhar|aadhaar)\b", re.I)
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
YEAR = rf"(?:{MONTH}\s+)?(?:19|20)\d{{2}}"
DATE = re.compile(rf"\b{YEAR}\s*(?:[-–—]|to)\s*(?:{YEAR}|present|current|ongoing)\b", re.I)
BULLET = re.compile(r"^(?:[-*•▪●➢]|\d+[.)])\s*")


def split_sections(text):
    section = "header"
    result = {"header": []}
    for raw in text.splitlines():
        line = raw.strip().strip("#").strip()
        if not line:
            continue
        label, _, value = line.partition(":")
        heading = re.sub(r"\s*(?:&|/)\s*", " and ", label.casefold().strip())
        heading = re.sub(r"^(?:\d+[.)]|[•▪])\s*", "", heading)
        key = ALIASES.get(" ".join(heading.rstrip(" -–—").split()))
        if section == "projects" and label.lower().strip() == "technologies" and value:
            key = None
        if key:
            section = key
            result.setdefault(key, [])
            line = value.strip()
        if line:
            result[section].append(line)
    return result


def items(line):
    return [part.strip() for part in re.split(r"[,;|•]", line) if part.strip()]


def clean_description(value):
    return "\n".join(re.sub(r"^\s*(?:[•▪●➢]|[-*]\s+)\s*", "", line).strip()
                     for line in value.splitlines()).strip()


def project_parts(text):
    # Keep unspaced punctuation in names such as HTTP:2 and client-server.
    return re.split(r":\s+|\s+[–—-]\s+", text, maxsplit=1)


def clean_extraction(content):
    """Normalise extracted fields before review. Never rewrite manual edits."""
    for row in content.projects:
        parts = project_parts(row.title)
        if len(parts) == 2 and (not row.description or row.description == parts[1]):
            row.title, row.description = parts
    for row in content.projects + content.experience:
        row.description = clean_description(row.description)
    content.achievements = [clean_description(line) for line in content.achievements]
    return content


def entries(lines, kind):
    rows = []
    for line in lines:
        clean = BULLET.sub("", line).strip()
        if not clean:
            continue
        if kind == "projects":
            match = re.match(r"(?:tech(?:nologies| stack)?|stack|tools)\s*:\s*(.*)", clean, re.I)
            if rows and match:
                rows[-1]["technologies"] = items(match[1])
                continue
            parts = project_parts(clean)
            continuation = BULLET.match(line) or len(clean) > 85 or clean.endswith(".")
            if rows and continuation and len(parts) == 1 and "|" not in clean:
                rows[-1]["description"] = (rows[-1]["description"] + "\n" + clean).strip()
                continue
            title, _, tech = parts[0].partition("|")
            rows.append(dict(title=title, description=parts[1] if len(parts) > 1 else "",
                             technologies=items(tech)))
            continue

        education = kind == "education"
        date_key = "years" if education else "duration"
        org = "institution" if education else "company"
        title = "degree" if education else "title"
        date = DATE.search(clean)
        if date:
            clean = (clean[:date.start()] + clean[date.end():]).strip(" ()|,—–-")
        if rows and not clean:
            rows[-1][date_key] = date[0] if date else ""
            continue
        parts = re.split(r"\s*\|\s*|\s+at\s+|\s+[-–—@]\s+|,\s+", clean, maxsplit=1)
        if rows and len(parts) == 1 and not rows[-1].get(org) and not BULLET.match(line):
            rows[-1][org] = clean
            if date:
                rows[-1][date_key] = date[0]
        elif rows and not education and not date and (BULLET.match(line) or len(parts) == 1):
            rows[-1]["description"] = (rows[-1].get("description", "") + "\n" + clean).strip()
        else:
            rows.append({title: parts[0], org: parts[1] if len(parts) > 1 else "",
                         date_key: date[0] if date else ""})
    return rows


def parse_local(text):
    sections = split_sections(text)
    data = {"contact": {}}
    contact = data["contact"]
    header = []
    for index, line in enumerate(sections["header"] + sections.get("private", [])):
        email = EMAIL.search(line)
        phone = PHONE.search(line)
        if email:
            contact.setdefault("email", email[0])
        if phone:
            contact.setdefault("phone", phone[0])
        for url in URL.findall(line):
            for domain in ("github", "linkedin"):
                if domain + ".com/" in url.lower():
                    contact.setdefault(domain, url.rstrip(".,;)"))
        if index >= len(sections["header"]):
            continue
        if email or phone or URL.search(line):
            # Some PDFs put the name and all contact details on one line.
            first = re.split(r"[|•]", line, maxsplit=1)[0].strip()
            if first == line or EMAIL.search(first) or PHONE.search(first) or URL.search(first):
                continue
            line = first
        line = re.sub(r"^name\s*:\s*", "", line, flags=re.I)
        if not PRIVATE.match(line) and line.lower() not in ("resume", "résumé", "cv", "curriculum vitae"):
            header.append(line)
    if header and len(header[0]) <= 80:
        data["name"] = header.pop(0)
    if header and len(header[0]) <= 110:
        data["headline"] = header.pop(0)
    data["summary"] = " ".join(sections.get("summary", []) or header)[:30000]
    data["skills"] = [skill for line in sections.get("skills", [])
                      for skill in items(BULLET.sub("", line).split(":", 1)[-1])][:500]
    data["achievements"] = [BULLET.sub("", row) for row in sections.get("achievements", [])][:200]
    for key in ("education", "experience", "projects"):
        data[key] = entries(sections.get(key, []), key)[:100]
    # Remove repeated header contacts from the introduction.
    for key in ("headline", "summary"):
        if key in data:
            for value in contact.values():
                data[key] = data[key].replace(value, "").strip(" |•")
    return clean_extraction(Profile.model_validate(data))


def redact(text, name=""):
    """Best effort only. Users inspect and trim this excerpt before transmission."""
    text = EMAIL.sub("[hidden]", text)
    text = re.sub(r"(?im)^\s*(?:[•*-]\s*)?(?:address|location|dob|date of birth|passport|aadhaar|name|email|mobile|phone)\s*[:=-].*$", "[hidden]", text)
    text = URL.sub("[hidden]", text)
    text = re.sub(r"(?i)\b(?:[a-z0-9-]+\.)+[a-z]{2,}/\S+", "[hidden]", text)
    text = re.sub(r"(?i)(?<!\w)@[\w.-]+", "[hidden]", text)
    text = re.sub(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{4}\b", "[hidden]", text)
    text = PHONE.sub("[hidden]", text)
    if len(name.strip()) > 1:
        text = re.sub(re.escape(name.strip()), "[hidden]", text, flags=re.I)
    return "\n".join(line for line in text.splitlines() if not PRIVATE.match(line.strip()))


def cloud_excerpt(text, profile):
    sections = split_sections(text)
    public = [key.title() + ":\n" + "\n".join(lines) for key, lines in sections.items()
              if key not in ("private", "header") and lines]
    # A resume without recognised headings previously produced an empty excerpt.
    # Leave the identity block out and let users inspect any remaining lines.
    if not public:
        public = [line for line in sections["header"][2:]
                  if not (EMAIL.search(line) or PHONE.search(line) or URL.search(line))]
    excerpt = "\n".join(public)
    for value in profile.contact.model_dump().values():
        if value:
            excerpt = excerpt.replace(value, "[hidden]")
    return redact(excerpt, profile.name)[:12000]
