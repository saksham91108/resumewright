# ResumeWright

Turn a PDF, DOCX or TXT resume into a static portfolio website. Compare four designs with the same sample profile, generate a portfolio from the web app or command line, then take the HTML and CSS with you.

**Try it without an API key.** The four previews and template tests run locally. Generating a portfolio from an uploaded resume currently requires Gemini. The [hybrid workflow](#planned-hybrid-workflow) is on the roadmap.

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

> [!IMPORTANT]
> Generation sends extracted resume text to Gemini, even when you run the app locally. Contact details are currently included. Use fictional data for testing. Google's [Gemini API terms](https://ai.google.dev/gemini-api/terms) require users to be at least 18 and prohibit submitting personal, sensitive or confidential information to unpaid services.

For generation, eligible users can obtain a key from [Google AI Studio](https://aistudio.google.com/apikey). Create a local `.env` file in the repository root and restart the server.

```dotenv
GEMINI_API_KEY=replace_with_your_key
```

Keep the key on the server. Never put it in browser code, a portfolio or a commit.

### Web app

1. Upload a PDF, DOCX or TXT file up to 10 MiB. The extracted text must contain at least 50 characters after trimming.
2. Select a design and click **Generate portfolio**.
3. Review the result against the source, especially names, dates, links and project descriptions. The model can make mistakes.
4. Download and extract the ZIP. Open `portfolio.html` in a browser and keep `style.css` beside it.

### Command line

Save a fictional resume as `demo.txt` in the repository root, then run the following command.

```bash
python app.py demo.txt
```

Choose a template from 1 to 4 when prompted. The CLI writes `output/portfolio.html` and `output/style.css`. Copy both files elsewhere before generating another portfolio to preserve the previous version.

### Scanned PDFs

The extractor first tries to read embedded PDF text. Its OCR fallback also needs [Tesseract](https://github.com/tesseract-ocr/tesseract) and [Poppler](https://poppler.freedesktop.org/) installed on the machine running the app. Check that both are on the system path.

```bash
tesseract --version
pdftoppm -v
```

For complex layouts, check the reading order carefully. A text-based PDF or DOCX can give cleaner results than a scan.

## How it works today

| Stage | Implementation |
| --- | --- |
| Read the document | [extractor.py](extractor.py) reads PDF text, DOCX paragraphs and tables, or plain text. |
| Check the input | [validator.py](validator.py) rejects empty or short input and cleans whitespace. |
| Structure the profile | [prompt_builder.py](prompt_builder.py) defines the JSON fields and instructs the model to use only supplied facts. [gemini_client.py](gemini_client.py) calls Gemini. |
| Prepare the result | [json_processor.py](json_processor.py) strips code fences, parses JSON and supplies defaults for missing top-level fields. |
| Render the site | [generator.py](generator.py) combines [shared markup](templates/base.html), [base styles](templates/base.css) and the chosen theme. |

## Planned hybrid workflow

The goal is to let someone finish a portfolio even when they have no API key, a provider is unavailable or a quota runs out. **These changes are planned.** The current generation path stops if Gemini fails.

```mermaid
flowchart TD
    A[Extract resume text] --> B[Parse fields locally]
    B --> C{Missing or ambiguous fields?}
    C -->|No| G[Review and edit profile]
    C -->|Yes| D{Cloud processing enabled?}
    D -->|No| G
    D -->|Yes| E[Mask personal details]
    E --> F[Try configured AI providers]
    F -->|Result or failure| G
    G --> H[Validate and render portfolio]
```

- [ ] Parse common sections and contact details locally with Python.
- [ ] Keep personal details local and mask them before any optional cloud request.
- [ ] Add Groq with GPT-OSS 120B as the first cloud option and retain Gemini as an optional provider.
- [ ] Switch only among providers the user has enabled. Preserve locally extracted fields if all requests fail.
- [ ] Let users correct fields and choose which contact details to publish before rendering.
- [ ] Compare providers on the same fictional resumes, tracking missing fields, incorrect values and invented claims.

## Deploy on Render

Create a [Render web service](https://render.com/docs/deploy-fastapi) connected to this repository. Use the repository root so the app can import the Python modules and find all four templates.

| Setting | Value |
| --- | --- |
| Branch | `main` |
| Runtime | Python |
| Root directory | Leave blank |
| Build command | `python -m pip install -r requirements.txt -r web/requirements.txt` |
| Start command | `python -m uvicorn web.main:app --host 0.0.0.0 --port $PORT` |
| Environment variable | `GEMINI_API_KEY` for resume generation |

After deployment, visit `/preview/signal` on the service URL to check template rendering without calling Gemini. Test generation separately with a fictional text file. The Python build command alone does not install the OCR system tools.

**Before accepting real resumes**, review provider terms, add access controls for generated files and define a deletion policy. The app removes the temporary upload after processing, but generated portfolios remain on the server filesystem. Anyone with the result link can access the files while they exist. Download the ZIP for a durable copy.

## Contributing

Run the template tests from the repository root without an API key.

```bash
python -m unittest discover -s tests
```

The [tests](tests/test_portfolios.py) check preview and export consistency, section links, missing fields, escaping and profile URLs. They do not measure AI extraction accuracy.

Open a pull request against `main` from a feature branch. For template changes, compare all four previews at desktop and phone widths. Use fictional resumes in examples, screenshots and test fixtures.

[Project owner](https://github.com/saksham91108) · [Contributors](https://github.com/saksham91108/resumewright/graphs/contributors) · [Report an issue](https://github.com/saksham91108/resumewright/issues)
