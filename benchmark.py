"""Exact field comparisons on the bundled fictional examples. Local unless opted in."""
import argparse
import re
from pathlib import Path

from local_parser import cloud_excerpt, parse_local
from providers import suggest
from resume_profile import Content

FIXTURES = Path(__file__).resolve().parent / "tests" / "fixtures"


def fields(value, path=""):
    if isinstance(value, dict):
        return {k: v for key, child in value.items()
                for k, v in fields(child, f"{path}.{key}").items()}
    if isinstance(value, list):
        return {k: v for index, child in enumerate(value)
                for k, v in fields(child, f"{path}[{index}]").items()}
    return {path: value} if value else {}


def score(expected, actual, source):
    truth, found = fields(expected), fields(actual)
    norm = lambda s: re.sub(r"\s+", " ", s.casefold())
    return {
        "missing": len(truth.keys() - found.keys()),
        "incorrect": sum(found[k] != truth[k] for k in truth.keys() & found.keys()),
        "extra": len(found.keys() - truth.keys()),
        "unsupported": sum(norm(v) not in norm(source) for v in found.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", action="append", choices=["groq", "gemini"], default=[])
    for_provider = parser.parse_args().provider
    for sample in ("engineer", "student"):
        text = (FIXTURES / f"{sample}.txt").read_text(encoding="utf-8")
        expected = Content.model_validate_json((FIXTURES / f"{sample}.json").read_bytes()).model_dump()
        draft = parse_local(text)
        local = draft.model_dump(exclude={"name", "contact"})
        print(sample, "local", score(expected, local, text))
        for service in for_provider:
            _, content = suggest(cloud_excerpt(text, draft), [service])
            if content:
                # The header is kept local and excluded from provider scoring.
                reference = {**expected, "headline": ""}
                print(sample, service, score(reference, content.model_dump(), text))
            else:
                print(sample, service, "unavailable")


if __name__ == "__main__":
    main()
