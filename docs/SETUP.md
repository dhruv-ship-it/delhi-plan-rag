# Setting ZoneWise up from zero

This takes you from an empty folder to the app running on your own machine. It is written
for Windows (PowerShell); the macOS and Linux differences are in
[their own section](#macos-and-linux) and are small.

**What you end up with:** the map and the question box at <http://localhost:8000>, backed by
a search index you built yourself from the source PDFs.

| Step | What | Takes |
| --- | --- | --- |
| 1 | Install Git, uv, Node and get a Groq key | 10 minutes, once |
| 2 | Clone and `uv sync` | 2 to 5 minutes (downloads the Python packages) |
| 3 | Create `.env` | 1 minute |
| 4 | Download the source PDFs | 1 minute, plus 2 manual downloads if needed |
| 5 | **Build the data** | **about 5 to 10 minutes**, plus a one-off ~130 MB model download |
| 6 | Build the web app | 1 to 2 minutes |
| 7 | Run it | seconds |

You do **not** need an API key to try it: without one, the app runs in *search-only mode*
(the map, the zone lookup and clause search all work; a question returns the clauses to
read instead of a written answer). A Groq key turns the written answers on.

---

## 1. Prerequisites

| You need | Check it with | Where to get it |
| --- | --- | --- |
| **Git** | `git --version` | <https://git-scm.com/downloads> |
| **uv** (installs Python 3.12 for you, so you do not install Python yourself) | `uv --version` | <https://docs.astral.sh/uv/getting-started/installation/> |
| **Node 18 or newer** (only to build the web app) | `node --version` | <https://nodejs.org> (the LTS version) |
| **A free Groq API key** (only for written answers) | | <https://console.groq.com/keys>; sign in, create a key, copy it. It starts with `gsk_` |

On Windows, uv installs from PowerShell with the one-liner on the uv page above. Open a
**new** terminal afterwards so `uv` is on the path.

## 2. Clone and install the Python packages

```powershell
git clone https://github.com/dhruv-ship-it/delhi-plan-rag.git
cd delhi-plan-rag
uv sync
```

`uv sync` creates a `.venv` folder, installs Python 3.12 if you do not have it, and installs
every dependency at the version pinned in `uv.lock`. Run everything after this as
`uv run ...` and you never need to activate anything.

Quick check that the install worked (this reads nothing secret and changes nothing):

```powershell
uv run python scripts/00_check_setup.py
```

It should end with `Setup OK`. Until step 3 it also says `.env file: not found` and
`answers: disabled`, which is expected.

## 3. Create your `.env`

```powershell
Copy-Item .env.example .env
```

Open `.env` in an editor and set these three lines (uncomment the model line if you like;
this is the default for Groq):

```ini
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_paste_your_key_here
LLM_MODEL=openai/gpt-oss-120b
```

Every other variable is optional and has a default; `.env.example` explains each one.
**`.env` is gitignored and must never be committed or pasted anywhere.** If you skip this
step the app still works in search-only mode.

## 4. Download the source PDFs

The source documents are not in the repository (they are large, and they belong to DDA and
the court). Fetch them:

```powershell
uv run python scripts/download_sources.py --dry-run     # shows the plan, downloads nothing
uv run python scripts/download_sources.py               # downloads what is missing
```

What to expect:

- `MPD47_GAZETTE_EN` (the Master Plan, about 16 MB) and `MPD47_FAQ` (about 0.5 MB) are
  direct PDF links on dda.gov.in and are downloaded into `data/raw/`. A file that already
  exists is skipped, and a download that is not really a PDF is thrown away.
- `MPD47_LANDUSE_PLAN` (about 17 MB, a scanned map of the land-use plan) is downloaded into
  `data/reference/`. The app never indexes it, but `01_check_sources.py` expects it, and
  `rebuild_all.ps1` stops at that check, so it is part of the setup.
- `DHC_YAMUNA_20240708` (the Delhi High Court order) is a web page, not a PDF, so the
  script cannot fetch it and **prints the exact manual steps**: open the URL it shows, save
  the page as a PDF (the page's own "download as PDF" link if it has one, otherwise the
  browser's Print, then Save as PDF) and save it as `data\raw\DHC_YAMUNA_20240708.pdf`.
  A PDF made a different way can paginate differently from the one this project was built
  on, so page numbers cited from this one document may differ slightly.
- If the script says **Python could not verify the server's TLS certificate**, see
  [Troubleshooting](#troubleshooting): download the two DDA files in a browser instead.

Then confirm everything is in place:

```powershell
uv run python scripts/01_check_sources.py
```

It should end with `OK`.

## 5. Build the data

The search index, the chunks and the map layers are **generated on your machine**; they are
not committed. One script runs the whole pipeline in the right order and stops at the first
failure:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\rebuild_all.ps1
```

(Add `-DryRun` first to see the steps without running them.)

**Time:** about 5 to 10 minutes on a laptop. Most of it is embedding the 653 chunks.

**What it does, and what it downloads:**

| Script | Does | Network |
| --- | --- | --- |
| `01_check_sources` | checks `data/sources.csv` against `data/raw/` | none |
| `02_extract` | PDFs to page text (`data/processed/pages.jsonl`), 1 to 2 minutes | none |
| `build_chapter_map` | which gazette pages belong to which chapter | none |
| `03_chunk` | page text to clause-sized chunks, about 25 seconds | none |
| `04_tag_zones` | tags each chunk with the planning zone it belongs to | none |
| `05_build_index` | the vector index (Chroma) and the keyword index (BM25), about 2.5 minutes | **downloads the embedding model, about 130 MB, once** |
| `06_fetch_layers` | the DDA map layers, about 25 seconds, only if `data/layers/dda` is empty | **gis.dda.org.in** |
| `build_gazetteer` | the Delhi Metro station list from OpenStreetMap | **Overpass API**, optional: if it fails the run continues and place names are looked up on Nominatim instead |

When it finishes it prints `rebuild complete` and the total time.

## 6. Build the web app

```powershell
cd web
npm ci
npm run build
cd ..
```

`npm ci` installs the six frontend dependencies from `package-lock.json`; `npm run build`
writes `web/dist`, which the backend then serves. You need Node only for this step.

## 7. Run it

```powershell
uv run python scripts/serve.py
```

Wait for the line `Application startup complete` (a few seconds: the indexes and the
embedding model load first). The first lines it prints tell you whether written answers are
**enabled** or the app is in **search-only mode**.

Open <http://localhost:8000>. That is the whole app, one window, no Node running.
<http://localhost:8000/api/health> says what loaded, and <http://localhost:8000/docs> is the
generated API documentation.

Click a point on the map, then ask a question such as *How much of my plot can I build on?*
[docs/DEMO.md](DEMO.md) has a three-minute script with the points to click.

To check that everything is in place (files, key, index, layers, port, free disk and
memory) in one go, and get the exact fix command for anything that is not:

```powershell
uv run python scripts/preflight.py --no-llm     # no network; drop --no-llm to also send one tiny Groq request
```

[docs/DEMO.md](DEMO.md#demo-day) has the full checklist for showing it live.

To check the Groq key on its own, before relying on it:

```powershell
uv run python -m app.llm
```

It lists the models your key may use and prints `ZoneWise online (groq/openai/gpt-oss-120b,
tools OK)` or the exact error. It never prints the key.

## Run the tests

```powershell
uv run pytest -m "not needs_data"     # the tests that need no built data (what CI runs)
uv run pytest                          # everything; needs steps 4 and 5 done first
uv run ruff check .                    # lint, must say "All checks passed!"
```

`scripts\check.ps1` runs lint, tests and the web build together and prints one summary
(add `-NoData -SkipWeb` for a quick pass on a fresh clone). No test needs an API key or a
network connection.

## Development mode (optional)

For hot reload on the React side, run the backend and the Vite dev server together:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

and open <http://localhost:5173>.

---

## Troubleshooting

| What you see | What it means | Fix |
| --- | --- | --- |
| `ZoneWise cannot start: the data it searches has not been built on this machine.` followed by a list of missing items | You started the server before step 4 and 5. This is expected on a fresh clone, not a bug | Do [step 4](#4-download-the-source-pdfs) and [step 5](#5-build-the-data), then start again |
| `download_sources.py` says **Python could not verify the server's TLS certificate** | Python rejected dda.gov.in's certificate; browsers often accept what Python rejects. It happened on the machine this guide was written on | Open each URL in a browser and save the file under the name shown: `https://dda.gov.in/sites/default/files/notice/275618.pdf` as `data\raw\MPD47_GAZETTE_EN.pdf`; `https://dda.gov.in/sites/default/files/notice/faqs_on_mpd-2047.pdf` as `data\raw\MPD47_FAQ.pdf`; `https://dda.gov.in/sites/default/files/planning%20files/land_use_plan_for_delhi2047.pdf` as `data\reference\MPD47_LANDUSE_PLAN.pdf`. Re-run `download_sources.py` (it skips what exists) to see what is still missing |
| Answers are slow, or a log line says **429** | Groq's free tier limits tokens per minute (8,000 for this model) and requests per day. The app retries up to four times, waiting as long as Groq asks | Wait a minute and ask again. If the daily limit is spent, the app still works in search-only mode and returns the clauses; tokens reset the next day |
| `503` on a question, or the page says answers are off | No usable key for the configured provider | Check `LLM_PROVIDER=groq` and a `GROQ_API_KEY` that starts with `gsk_` in `.env`, then restart. `uv run python -m app.llm` tells you exactly what is wrong |
| `error while attempting to bind on address ... 8000` | Another program is using port 8000 (often an earlier copy of this server) | Use another port: `uv run python scripts/serve.py --port 8001` and open that address. Or find the old one: `Get-NetTCPConnection -LocalPort 8000` then `Stop-Process -Id <OwningProcess>` |
| `running scripts is disabled on this system` (PowerShell) | The execution policy blocks `.ps1` files | Run it as `powershell -ExecutionPolicy Bypass -File scripts\rebuild_all.ps1`. That applies to one command and changes nothing on the machine |
| `uv` is not recognised | The terminal was open before uv was installed | Open a new terminal |
| `npm ci` fails, or the build complains about the Node version | Node is older than 18 | Install the current LTS from nodejs.org |
| After `uv sync`, `import anthropic` fails with `ModuleNotFoundError: No module named 'anthropic.types.beta....'` (or `00_check_setup.py` says `import anthropic: FAILED`) | **Windows' 260-character path limit.** One of that package's file names is very long, and when the repository sits in a deep folder the file is not created. It happened when the repository was cloned about 160 characters deep | Clone close to the drive root, for example `C:\code\zonewise` (keep the full path under about 90 characters), delete `.venv` and run `uv sync` again |
| `There is not enough space on the disk`, or a build or install stops half way | The drive is full. `uv` and `npm` keep caches on `C:` | Free a few GB on the system drive before building (`uv cache clean` and `npm cache clean --force` both reclaim space and cost a re-download) |
| The page at <http://localhost:8000> shows an API message instead of the app | `web/dist` has not been built | Do [step 6](#6-build-the-web-app) |
| No coloured zone overlays on the map | `data/layers/dda` is empty | `uv run python scripts/06_fetch_layers.py` (needs a connection to gis.dda.org.in) |
| `05_build_index` stops while downloading the model | The one-off model download (about 130 MB) failed | Check the connection and run `uv run python scripts/05_build_index.py` again; the script is safe to re-run |

---

## macOS and Linux

Everything above works unchanged except the PowerShell-only parts:

- **Install uv** with the shell installer on the uv page, and Node and Git from your
  package manager.
- **Copy the template** with `cp .env.example .env`.
- **Build the data**: `rebuild_all.ps1` is a Windows convenience wrapper. Run its steps
  yourself, in this order, each from the repository root:

  ```bash
  uv run python scripts/01_check_sources.py
  uv run python scripts/02_extract.py
  uv run python scripts/build_chapter_map.py
  uv run python scripts/03_chunk.py
  uv run python scripts/04_tag_zones.py
  uv run python scripts/05_build_index.py
  uv run python scripts/06_fetch_layers.py          # skip if data/layers/dda already has files
  uv run python scripts/build_gazetteer.py          # optional
  ```

- **Port in use:** `lsof -i :8000`, then `kill <pid>`, or use `--port 8001`.
- **Dev mode:** run `uv run python scripts/serve.py` in one terminal and
  `cd web && npm run dev` in another, then open <http://localhost:5173>.

None of this has been run on macOS or Linux by the author; the scripts are plain Python and
the paths use forward slashes, so differences should be limited to the commands above.
