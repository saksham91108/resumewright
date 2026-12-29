# ResumeWright

Turn a PDF, DOCX or TXT resume into a static portfolio website. Compare four designs with the same sample profile, generate a portfolio from the web app or command line, then take the HTML and CSS with you.

**No API key required.** Parse a resume, correct the draft, preview any of the four themes and download a complete site. With [Groq configured](#optional-ai-assistance), you can choose an AI first draft or continue locally.

[Quick start](#quick-start) · [Templates](#templates) · [Generation](#generate-a-portfolio) · [Deployment](#deploy-on-render) · [Contributing](#contributing)

## Quick start

Run these commands from a terminal with Python 3 and Git installed.

```bash
git clone https://github.com/saksham91108/resumewright.git
cd resumewright
python -m venv .venv
```

Activate the environment with the command for your shell.

| Shell | Command |
| --- | --- |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| macOS or Linux | `source .venv/bin/activate` |

From the repository root, install both sets of dependencies and start FastAPI.

```bash
python -m pip install -r requirements.txt -r web/requirements.txt
python -m uvicorn web.main:app --reload
```

Open [localhost:8000](http://127.0.0.1:8000), choose a template and select **Preview**. Each design uses the fictional profile in [web/sample.json](web/sample.json), so you can compare layouts without uploading a file.

## Templates

| Design | Visual style | Local preview |
| --- | --- | --- |
| **Ledger** | Dark editorial layout with serif headings, copper accents and numbered sections | [Open Ledger](http://127.0.0.1:8000/preview/ledger) |
| **Terminal** | Monospace type, command-style navigation and pixel artwork | [Open Terminal](http://127.0.0.1:8000/preview/terminal) |
| **Signal** | Light layout with a personal monogram, profile column and experience timeline | [Open Signal](http://127.0.0.1:8000/preview/signal) |
| **Dynamic** | Bold typography, colourful project cards and motion that respects reduced-motion preferences | [Open Dynamic](http://127.0.0.1:8000/preview/dynamic) |

The web app and CLI share a renderer. It hides empty sections and builds navigation from the sections present in the profile. The exported site works offline with both files in the same folder.

## Generate a portfolio

### Web app

1. Select a PDF, DOCX or TXT file and a design. Uploads are limited to 10 MiB and the extracted text must be between 50 and 100,000 characters.
2. Click **Review draft**. If Groq is enabled, check the masked excerpt, then choose **Send text to Groq & build draft** or **Continue locally**. Compare the extracted text with the editable profile. Add or remove projects, jobs and education entries as needed.
3. Check the contact fields you want to publish. They all start unchecked. Check free text for any personal details as well.
4. Reorder entries with Move up and Move down, or undo the last removal. On desktop, switch between the live portfolio and original text alongside your fields. Full preview works on mobile and desktop. Download the ZIP before leaving the page.
5. Extract the archive and open `portfolio.html` with `style.css` beside it. To publish on a static host, use `index.html` as the HTML filename.

**Where does the data go?** Web uploads go to the server running ResumeWright. The default parser runs there without calling an AI service. Run the app on your own machine to keep uploads on your device. Temporary file copies are removed after extraction. Preview and ZIP responses are built in memory. The editor does not save drafts or create shareable result URLs.

### Command line

Try the included fictional resume from the repository root.

```bash
python app.py tests/fixtures/engineer.txt
```

Review the proposed profile in the terminal. Choose `e` to create an editable JSON file at a new path, edit it locally and reload it. Choose `y` to accept, then confirm individual contacts and select a template. Store drafts outside the repository and delete them when finished. The CLI overwrites `output/portfolio.html` and `output/style.css` on the next run.

### Optional AI assistance

Copy [.env.example](.env.example) to `.env` in the project root. Set only the keys you plan to offer, then restart the server. Keep keys out of Git and browser code.

| Provider | Key | Default model | Optional override |
| --- | --- | --- | --- |
| [Groq](https://console.groq.com/keys) | `GROQ_API_KEY` | `openai/gpt-oss-120b` | `GROQ_MODEL` |
| [Gemini](https://aistudio.google.com/apikey) | `GEMINI_API_KEY` | `gemini-3.6-flash` | `GEMINI_MODEL` |

Set `GROQ_API_KEY` on the server to enable the first-draft choice. No provider is called on upload. Only the reviewed excerpt goes to Groq after confirmation. Name and contact fields come from the local draft. The editor uses Groq sections when they contain text matched to the excerpt and falls back to local sections for missing or rejected results. Check for omitted entries or incorrectly grouped facts. **Restore local draft** resets the replaced sections, including any subsequent edits to those sections. A failed request leaves the local draft available.

For follow-up help, open **Optional AI assistance**. The app masks common identifiers and excludes recognised contact sections. If headings are missing, it may use lines after the first two lines of the header. This is a best-effort filter. Remove any remaining personal or confidential details before sending. Check the providers you approve for that request, then click **Send excerpt for suggestions**. Keep only suggestions supported by the original document.

If both providers are checked, Groq runs first. Gemini is tried only when Groq fails or provides no usable content. If neither is available, continue editing locally. On the CLI, pass `--provider groq` and/or `--provider gemini` and confirm the displayed excerpt. The CLI uses supported provider fields in the draft before review. Use no flags for local processing.

> [!IMPORTANT]
> Check provider terms before using cloud assistance. [Gemini API terms](https://ai.google.dev/gemini-api/terms) require users to be at least 18 and prohibit submitting personal, sensitive or confidential information to unpaid services. A locally hosted app still sends the approved excerpt to a selected cloud provider.

### Scanned PDFs

The extractor first tries to read embedded PDF text. Its OCR fallback also needs [Tesseract](https://github.com/tesseract-ocr/tesseract) and [Poppler](https://poppler.freedesktop.org/) installed on the machine running the app. Check that both are on the system path.

```bash
tesseract --version
pdftoppm -v
```

For complex layouts, check the reading order carefully. A text-based PDF or DOCX can give cleaner results than a scan.

## Hybrid workflow

```mermaid
flowchart TD
    A[Extract and validate text] --> B[Parse locally]
    B -->|Local or no key| C[Review draft]
    B -->|Optional| D[Check masked excerpt]
    D -->|Consent| E[Parse with Groq]
    E -->|Validated sections or local fallback| C
    D -->|Skip| C
    C -->|Confirm fields| F[Validate profile]
    F --> G[Preview or export]
```

[extractor.py](extractor.py) reads the file and [validator.py](validator.py) cleans the text. [local_parser.py](local_parser.py) recognises common English headings, dates, lists and contact details. Multi-column layouts, unusual headings and unlabelled project descriptions can be misclassified. Compare the draft with the original before publishing.

[providers.py](providers.py) handles optional requests and fallback. [resume_profile.py](resume_profile.py) checks data types and structure. Neither the parser nor schema validation guarantees factual accuracy. [generator.py](generator.py) renders the selected theme for both interfaces.

## Deploy on Render

Create a [Render web service](https://render.com/docs/deploy-fastapi) connected to this repository. Use the repository root so the app can import the Python modules and find all four templates.

| Setting | Value |
| --- | --- |
| Branch | `main` |
| Runtime | Python |
| Root directory | Leave blank |
| Build command | `python -m pip install -r requirements.txt -r web/requirements.txt` |
| Start command | `python -m uvicorn web.main:app --host 0.0.0.0 --port $PORT` |
| Optional environment variables | `GROQ_API_KEY`, `GEMINI_API_KEY` |

For a first deployment leave both keys blank. Open `/preview/signal`, then upload [the fictional resume](tests/fixtures/engineer.txt), edit a field and verify the ZIP. The Python build alone does not install OCR system tools.

**Before enabling AI on a public server**, add access controls and billing limits. Any visitor can use configured providers. Each uploaded draft gets up to three AI requests within 30 minutes. An HTTP-only session cookie binds each ticket to a browser, with ten requests per session per hour. Each worker permits two concurrent AI requests and six requests per minute. The rolling 24-hour allowance defaults to 80 provider slots per worker. Set `AI_DAILY_LIMIT` to adjust it. Selecting both providers reserves two slots even if the first succeeds. A restart resets the counters. Tickets are held in memory and require a single worker or sticky routing. Restarting the service invalidates them. These limits do not authenticate users or guarantee a spending limit. Review upload limits, logging and retention at the hosting layer.

## Tests and comparison

```bash
python -m unittest discover -s tests
python benchmark.py
```

The tests use simulated provider responses. The benchmark checks two fictional resumes against hand-labelled JSON. It counts missing values, mismatches, extra values and values absent from the source text. Array order matters. A paraphrase can count as unsupported. This is a regression check, not an accuracy estimate for real resumes.

To compare live providers on the bundled examples, configure keys and run the following command. This sends the filtered fixture excerpts to both services and may incur charges. The comparison excludes the headline kept in the local header.

```bash
python benchmark.py --provider groq --provider gemini
```

## Contributing

Open a pull request against `main` from a feature branch. For template changes, compare all four previews at desktop and phone widths. Use fictional resumes in examples, screenshots and test fixtures.

[Project owner](https://github.com/saksham91108) · [Contributors](https://github.com/saksham91108/resumewright/graphs/contributors) · [Report an issue](https://github.com/saksham91108/resumewright/issues)
