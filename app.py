"""Generate a portfolio locally. Optional cloud suggestions require explicit consent."""
import argparse
import json
from pathlib import Path

from pydantic import ValidationError as ProfileError

from extractor import ExtractionError, extract_text
from generator import choose_template, render_portfolio
from local_parser import cloud_excerpt, parse_local
from providers import suggest
from resume_profile import Profile
from validator import ValidationError, validate_and_clean


def review(profile):
    """Allow an editable JSON draft without writing personal data automatically."""
    print(profile.model_dump_json(indent=2))
    while True:
        choice = input("Use draft [y], edit in a JSON file [e], or cancel [q]? ").lower().strip()
        if choice == "q":
            return None
        if choice == "y" and profile.name:
            return profile
        if choice == "e":
            path = Path(input("New local JSON path (keep private): ").strip())
            try:
                with path.open("x", encoding="utf-8") as file:
                    file.write(profile.model_dump_json(indent=2))
                while True:
                    if input("Edit and save the file. Enter to reload, q to cancel: ") == "q":
                        return None
                    try:
                        profile = Profile.model_validate_json(path.read_text(encoding="utf-8"))
                        print(profile.model_dump_json(indent=2))
                        break
                    except ProfileError:
                        print("Check the JSON structure and field types.")
            except OSError:
                print("Choose a writable path that does not already exist.")
        elif not profile.name:
            profile.name = input("Display name: ").strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resume")
    parser.add_argument("--provider", choices=["groq", "gemini"], action="append", default=[])
    args = parser.parse_args()
    try:
        text = validate_and_clean(extract_text(args.resume))
        profile = parse_local(text)
    except (ExtractionError, ValidationError, ProfileError) as exc:
        parser.error(str(exc))
    if args.provider:
        excerpt = cloud_excerpt(text, profile)
        print("Check for remaining private details before sending to", ", ".join(args.provider))
        print(excerpt)
        if excerpt and input("Send this excerpt? [y/N] ").strip().lower() == "y":
            provider, content = suggest(excerpt, args.provider)
            if content:
                for key, value in content.model_dump().items():
                    if value and not getattr(profile, key):
                        print(provider, key, json.dumps(value, ensure_ascii=False))
                        if input("Use suggestion? [y/N] ").lower() == "y":
                            profile = Profile.model_validate({**profile.model_dump(), key: value})
            else:
                print("No suggestions available. Continuing locally.")
    profile = review(profile)
    if profile is None:
        return
    data = profile.model_dump()
    for key, value in list(data["contact"].items()):
        if value and input(f"Publish {key} ({value})? [y/N] ").lower() != "y":
            del data["contact"][key]
    print("Saved", render_portfolio(data, choose_template()))


if __name__ == "__main__":
    main()
