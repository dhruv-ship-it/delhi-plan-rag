# ZoneWise

[![CI](https://github.com/dhruv-ship-it/delhi-plan-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/dhruv-ship-it/delhi-plan-rag/actions/workflows/ci.yml)

**Click a point on a map of Delhi and ask what you are allowed to build there.**

Delhi's development rules are not the same everywhere. The same question — "how much of
my plot can I build on?" — has one answer inside a Transit Oriented Development zone,
another in the High Density Corridor along UER-II, another on the Yamuna floodplain, and
another on an ordinary plot governed by the general norms. The Master Plan for Delhi 2047
runs to 505 pages of gazette notification, and **almost nobody knows which zone their own
plot is in**, so almost nobody can find the paragraph that applies to them.

ZoneWise closes that gap. It looks up the planning zones that contain your point, and
uses them to decide which clauses can possibly apply before it searches at all. Every
sentence of every answer carries a citation you can click through to the clause, with
its page number in the original PDF. When the documents do not answer the question, it
says so instead of guessing.

> **Not legal advice.** ZoneWise reports what the published documents say. Always check
> the official DDA documents before acting.

> **Picking this project up?** [**docs/PROJECT_STATUS.md**](docs/PROJECT_STATUS.md) covers
> what is built, what a human has actually checked and what is still open. Start there.
> **Showing it to someone?** [**docs/DEMO.md**](docs/DEMO.md) is a three-minute script
> with the observed clause ids at each point.

---

## Start here

*For a first-time reader: the professor, a teammate, or you in three weeks.*

### What it is

ZoneWise answers questions about Delhi's Master Plan 2047 for a **specific place**: you click a point on a map, ask what you may build there, and it finds the planning zones that contain the point, searches only the clauses that can apply, and answers with a citation for every sentence, or says it cannot answer.
It is written from scratch in Python (FastAPI) and React with no RAG or agent framework: the chunking, the hybrid search, the answer checking and the agent loop are all in this repository, so every step can be read and tested.
It is both a course project and a working application: [docs/SETUP.md](docs/SETUP.md) gets it running on a laptop, and [docs/DEMO.md](docs/DEMO.md) is a three-minute demo script.

### Why it is a GenAI project

| GenAI technique | What it does here | Where to read it |
| --- | --- | --- |
| **LLM answers grounded in retrieved text (RAG)** | A language model (Groq's `openai/gpt-oss-120b`; Anthropic's Claude also works) writes the answer, but only from the six clauses retrieval hands it, each numbered as a source. It is told that source text is data and never an instruction | `app/answer.py`: `answer_point`, `build_user_message`, `SYSTEM_PROMPT` |
| **Embeddings and hybrid retrieval** | Every clause is embedded (`BAAI/bge-small-en-v1.5`) into a Chroma vector store; BM25 handles exact strings such as `4.2.1` or `2000 sqm`; the two rankings are fused with reciprocal rank fusion (k = 60). An optional cross-encoder reranker is off by default | `app/indexing.py`, `app/retrieval.py`, `app/rerank.py` |
| **Location-aware retrieval** (this project's own idea) | The clicked point is looked up in DDA's GIS layers first; the zones found exclude clauses that belong to other zones, add the zone's words to the query, and boost clauses about the zone | `app/spatial.py`, `app/location.py` |
| **A tool-calling agent** | For a question that names a place in words, the model chooses between three tools (`locate_place`, `get_zones`, `search_clauses`) and may cite only clauses its own search returned | `app/agent.py` |
| **Structured JSON output** | The model must reply with one JSON object, a list of sentences each carrying its citations. Code parses and validates it, retries once with the faults named, then refuses | `app/answer.py`: `parse_answer_object`, `structural_problems` |
| **An LLM claim checker** | A second model call is shown each sentence next to only the clause it cites and asked whether the clause says it; a sentence judged `unsupported` is dropped (`SUPPORT_CHECK=enforce`) | `app/answer.py`: `run_support_check`, `enforce_support` |
| **Abstention** | Distinct, named reasons to decline instead of guessing; two of them (outside Delhi, retrieval too weak) are decided before the model is called at all | `app/answer.py`: `is_weak`, `_abstain` |
| **Evaluation** | recall@k and MRR with bootstrap confidence intervals over 57 human-verified questions | `eval/`, [results below](#evaluation) |

[docs/CODE_TOUR.md](docs/CODE_TOUR.md) follows one request through all of this, file by file.

### Quick start

Full instructions, with the time each step takes and a troubleshooting table, are in **[docs/SETUP.md](docs/SETUP.md)**. In short, on Windows, with [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/), Node 18+ and a free [Groq key](https://console.groq.com/keys):

```powershell
git clone https://github.com/dhruv-ship-it/delhi-plan-rag.git
cd delhi-plan-rag
uv sync
Copy-Item .env.example .env              # then set LLM_PROVIDER=groq and GROQ_API_KEY=gsk_...
uv run python scripts/download_sources.py          # the source PDFs (SETUP.md explains the manual ones)
powershell -ExecutionPolicy Bypass -File scripts\rebuild_all.ps1     # builds the index, 5 to 10 minutes
cd web; npm ci; npm run build; cd ..
uv run python scripts/serve.py           # then open http://localhost:8000
```

The search index, the chunks and the map layers are generated on your machine, not committed, so the build step is not optional. Without a key the app still runs in *search-only mode* (map, zone lookup and clause search; a question returns the clauses to read instead of a written answer). Before showing it to anyone, run `uv run python scripts/preflight.py`.

### Project structure

| Folder | What is in it |
| --- | --- |
| `app/` | The Python package: config, the LLM wrapper, PDF extraction, chunking, zone tagging, indexing, retrieval, reranking, location logic, spatial lookup, geocoding, answering, the agent, the HTTP API, and the setup helpers `download` and `preflight` |
| `scripts/` | The numbered pipeline scripts (`00_` to `09_`, run in order), `serve.py`, `preflight.py`, `download_sources.py`, the Windows helpers `rebuild_all.ps1`, `dev.ps1`, `check.ps1`, and a few tools |
| `scripts/analysis/` | One-off analysis and diagnosis scripts that are not part of the pipeline, the app or the evaluation |
| `web/` | The React + Vite frontend: the map, zone chips, answer panel, clause drawer |
| `tests/` | 693 pytest tests; none needs an API key or an outside network |
| `eval/` | The evaluation: verified questions, metrics, the runner, and its results |
| `data/` | `sources.csv` (every document), small committed files, and gitignored folders the pipeline fills: `raw/`, `processed/`, `index/`, `layers/dda/`, `gazetteer/`, `logs/` |
| `docs/` | The documentation listed below |
| `reports/` | Run reports written for a human to read; `reports/README.md` says which are current, and `reports/archive/` keeps the superseded ones |
| `DECISIONS.md` | Every design choice, numbered, with what was rejected and why (120 entries) |

### Documentation

| Read | For |
| --- | --- |
| [docs/SETUP.md](docs/SETUP.md) | Getting it running from zero, with troubleshooting |
| [docs/DEMO.md](docs/DEMO.md) | The three-minute demo script, and the demo-day checklist |
| [docs/CODE_TOUR.md](docs/CODE_TOUR.md) | A two-page map of the code: where each part lives and how one request flows |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How it works, stage by stage, with a diagram for each |
| [docs/DATA.md](docs/DATA.md) | The documents, the chunks, the tags and the map layers |
| [docs/LEARNING_NOTES.md](docs/LEARNING_NOTES.md) | Every AI-engineering concept the project uses, explained |
| [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | What is built, what a human has checked, what is open |
| [docs/DEPLOY.md](docs/DEPLOY.md) | The Azure deployment runbook (planned, not yet carried out) |
| [eval/README.md](eval/README.md) | How the evaluation works and how questions are verified |
| [DECISIONS.md](DECISIONS.md) | Why each choice was made |
| [reports/README.md](reports/README.md) | Which run reports are current |

### Team

| Name | Role |
| --- | --- |
| `Dhruv Ranjan` | |
| `Ishant Singh` | |
| `Aviral Jain` | |

### Limitations

- **The evaluation is small.** 49 answerable questions and 8 that should be refused, so the confidence intervals are wide; see [Evaluation](#evaluation).
- **Written answers are not yet scored.** Retrieval is measured; whether a cited clause really supports the sentence citing it is checked by a second model call, which is evidence and not proof. A human read of 17 answers found 8 right, 4 thin and 5 wrong ([Known limitations of the answers](#known-limitations-of-the-answers)).
- **Three documents are indexed** (the Master Plan gazette, the DDA's FAQ on it, one High Court order). Six DDA explainer pamphlets are scans with no text layer and are not indexed.
- **English only.** A question asked in Hindi is not supported.
- **Zone boundaries are approximate**: they come from DDA's web GIS service, not a survey, and one planning zone (the Walled City) is missing from DDA's layer.
- **The abstention threshold is provisional**, and no single retrieval score separates the unanswerable questions cleanly.
- **The Azure deployment is planned, not done**: the container image has never been built, and nothing has been deployed.

### Not legal advice

ZoneWise reports what the published documents say, with the clause and page behind every sentence. Read the clause, and check with DDA before acting on any of it.

---

## What it does

- **Point-aware retrieval.** `get_zones(lat, lon)` answers from DDA's own GIS layers:
  which of the 17 planning zones, and whether the point is in a TOD zone, the High
  Density Corridor, a land pooling area, Zone O (the Yamuna floodplain), a Regional Park
  (the Ridge) or a Low Density Area.
- **Hybrid search.** Embeddings for meaning, BM25 for exact strings like `4.2.1`, `FAR`
  and `2000 sqm`, fused with reciprocal rank fusion.
- **Three location steps.** Clauses whose own policy is a zone you are *not* in are
  dropped; your zone's words are added to the query; clauses about your zone are boosted.
  Two of the six topics — Zone O and the Ridge — can only boost, because MPD-2047 has no
  policy section for either, and the plan not containing something is a finding worth
  encoding rather than papering over.
- **An optional cross-encoder reranker.** Off by default: it rescores the top 20 by
  reading query and chunk together, and costs 2.4 s a query against 0.031 s without it.
  The evaluation scores it as its own configuration so the trade can be decided on
  numbers.
- **Citations on every sentence,** validated in code. A marker that names a source that
  was never supplied, or a sentence with no marker, is rejected and retried once; if the
  second attempt also fails the answer is thrown away.
- **Abstention as a first-class outcome,** with several distinct reasons. Two of them never
  reach the model at all, and the pre-check reads a raw retrieval score rather than the
  fused one — a fused score only encodes rank position, so it is the same whatever was
  asked.
- **An agent** for questions that name a place instead of giving a point: it geocodes,
  looks up the zones, searches, and may only cite clauses its own search returned.
  Geocoding tries a local metro-station gazetteer before the network.
- **A map interface** with seven toggleable zone overlays, zone chips for the clicked
  point, clickable citation chips and a clause reader.
- **An evaluation harness** with recall@k, MRR and bootstrap confidence intervals,
  which refuses to score questions a human has not verified.
- **A verification screen** for doing that checking: a dev-only tab that shows one
  question with its clause text, its point and the current top 5, with a live leakage
  warning and keyboard shortcuts.
- **A deploy kit**: a two-stage Dockerfile carrying code only, a GitHub Actions workflow
  that pushes it to ghcr.io, a data bundle the container fetches and verifies at startup,
  and [docs/DEPLOY.md](docs/DEPLOY.md) for Azure App Service, click by click.

---

## Architecture

```mermaid
flowchart TB
    subgraph Indexing["Indexing, run once (scripts/)"]
        PDF["Source PDFs<br/>data/raw/"] --> EX["02_extract<br/>app/extract.py"]
        EX --> PAGES["pages.jsonl<br/>528 pages"]
        PAGES --> CH["03_chunk<br/>app/cleaning.py<br/>app/chunking.py"]
        CH --> CHUNKS["chunks.jsonl<br/>653 chunks"]
        CHUNKS --> TAG["04_tag_zones<br/>app/tagging.py"]
        TAG --> IDX["05_build_index<br/>app/indexing.py"]
        IDX --> CHROMA[("Chroma<br/>653 vectors")]
        IDX --> BM25[("BM25<br/>10,450 terms")]
        GIS["DDA GIS<br/>gis.dda.org.in"] --> FETCH["06_fetch_layers"]
        FETCH --> LAYERS[("8 GeoJSON layers")]
    end

    subgraph Query["Query, per request"]
        USER(["User clicks a point<br/>and asks a question"]) --> API["FastAPI<br/>app/api.py"]
        API --> SPAT["get_zones<br/>app/spatial.py"]
        LAYERS -.-> SPAT
        SPAT --> LOC["exclude / expand / boost<br/>app/location.py"]
        LOC --> RET["hybrid search<br/>app/retrieval.py"]
        CHROMA -.-> RET
        BM25 -.-> RET
        RET --> ANS["answer_point<br/>app/answer.py"]
        ANS --> LLM["LLM: Groq or Claude<br/>app/llm.py"]
        LLM --> VAL{"every sentence<br/>cited?"}
        VAL -->|yes| OUT(["Cited answer"])
        VAL -->|"no, twice"| ABS(["Abstain"])
    end
```

`docs/ARCHITECTURE.md` has the same thing in detail, with a diagram per stage and the
file and function behind every step.

---

## The indexing pipeline

Run in order. Each script stands alone, is safe to re-run, and prints a summary.

```powershell
uv run python scripts/00_check_setup.py        # environment and dependencies
uv run python scripts/01_check_sources.py      # data/sources.csv against data/raw/
uv run python scripts/02_extract.py            # PDFs  -> pages.jsonl          (~2 min)
uv run python scripts/build_chapter_map.py     # which gazette pages are which chapter
uv run python scripts/03_chunk.py              # pages -> chunks.jsonl         (~25 s)
uv run python scripts/04_tag_zones.py          # add the zone tags             (~1 s)
uv run python scripts/05_build_index.py        # Chroma + BM25                 (~2.5 min)
uv run python scripts/06_fetch_layers.py       # DDA map layers, needs network (~25 s)
uv run python scripts/07_test_points.py        # six test points + preview map
uv run python scripts/08_eval_points.py        # eval/points.json
uv run python scripts/09_draft_questions.py    # OVERWRITES eval/questions_draft.jsonl; not part of a rebuild
```

`03` must run before `04`, and both before `05`. The first run of `05` downloads about
130 MB of embedding weights into `data/index/models`.

## The query pipeline

1. **`get_zones(lat, lon)`** — an STRtree lookup against the DDA polygons.
2. **Exclusion** — drop chunks whose `zone_primary` is a policy the point is not in.
   Chunks with no primary zone are never dropped, so the general norms always stay.
3. **Query expansion** — append the point's zone words, so a question containing no
   zone words can still reach the right policy. Only for the four zones that have a
   policy section of their own; for Zone O and the Ridge the words would name a place
   rather than a policy, and replace the question (D-086).
4. **Hybrid retrieval** — dense and BM25 each return 30, fused with RRF at k = 60.
5. **Boost** — multiply the fused score of chunks about the point's zones by 1.5.
6. **Answer** — the top 6 go to the model as numbered sources, and it replies with one
   JSON object: a list of sentences, each carrying the sources it came from (D-088).
7. **Validate** — structurally: the object parses, every sentence has at least one
   citation, every citation is a source that was supplied. Retry once with the faults
   named; then abstain, with the clauses still returned.

---

## Data sources

Everything ZoneWise knows comes from four public documents and one GIS service. The
full list with download dates lives in `data/sources.csv`.

| Source | Publisher | Use |
| --- | --- | --- |
| [Master Plan for Delhi 2047, gazette notification](https://dda.gov.in/sites/default/files/notice/275618.pdf) | MoHUA / DDA, 20 Aug 2026 | The plan itself. English pages 640-1144 of the bilingual gazette. 546 of the 653 chunks. |
| [FAQs on MPD-2047](https://dda.gov.in/sites/default/files/notice/faqs_on_mpd-2047.pdf) | DDA | 99 question-and-answer chunks. |
| [Delhi High Court order, 8 July 2024](https://indiankanoon.org/doc/28108780/) | Delhi High Court | Yamuna floodplain encroachments. 8 chunks. |
| [GNCTD report to the NGT, OA 572/2024](https://www.greentribunal.gov.in/) | GNCTD | Floodplain demarcation. **Not indexed** since 21 Oct 2026: its text layer is unreadable OCR and it crowded out usable clauses (D-105). |
| [DDA GIS portal](https://gis.dda.org.in/) | DDA | The zone polygons: NCT boundary, planning zones, TOD, HDC, land pooling, regional parks, low density areas. |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) via the Overpass API | OSM contributors | The Delhi Metro station gazetteer, used to resolve a place name without a geocoding request. |

**OpenStreetMap attribution.** Map tiles, the geocoder and the station gazetteer are all
OpenStreetMap data: &copy; [OpenStreetMap](https://www.openstreetmap.org/copyright)
contributors, published under the
[Open Database License](https://opendatacommons.org/licenses/odbl/). Geocoding is by
[Nominatim](https://nominatim.openstreetmap.org/), used within its usage policy: one
request a second, an identifying User-Agent, every result cached, and the search bounded
to a box around Delhi. The gazetteer is built by `scripts/build_gazetteer.py` in a single
Overpass request and is gitignored, because it is OSM's data and the script rebuilds it.

**On the GIS layers.** DDA states no licence or terms of use anywhere on the service, so
ZoneWise does not redistribute the data. `scripts/06_fetch_layers.py` downloads it
politely (one request a second, an identifying User-Agent) into a gitignored folder, and
`data/layers/manifest.json` is committed instead so the repository still records exactly
what was fetched and when.

---

## Running it

**Requirements:** Python 3.12 and [uv](https://docs.astral.sh/uv/). Node 18+ for the
frontend. No API key is needed for search; one is needed for written answers.

```powershell
git clone https://github.com/dhruv-ship-it/delhi-plan-rag.git
cd delhi-plan-rag
uv sync

Copy-Item .env.example .env        # then put a real key in it when you have one
```

Fetch the source PDFs into `data/raw/` (named `<doc_id>.pdf`, see `data/sources.csv`) with
`uv run python scripts/download_sources.py`, which prints the exact manual steps for the one
that is a web page, then run the indexing pipeline above, or `scripts\rebuild_all.ps1` which
runs it in order. [docs/SETUP.md](docs/SETUP.md) walks through all of it.

**Start the backend:**

```powershell
uv run python scripts/serve.py
# http://localhost:8000/api/health   what is loaded
# http://localhost:8000/docs         the generated API docs
```

**The interface**, in development (hot reload, proxies `/api` to port 8000):

```powershell
cd web
npm install
npm run dev
# http://localhost:5173
```

Or build it once and let FastAPI serve everything on one port:

```powershell
cd web; npm run build; cd ..
uv run python scripts/serve.py
# http://localhost:8000
```

Before a demo, `uv run python scripts/preflight.py` checks the files, the key, the index, the
port, free disk and memory, and prints the fix for anything that is wrong.

**Without an API key** the app runs in search-only mode: the map, the zone lookup and
clause search all work, and a question returns the clauses to read rather than a written
answer.

**Ask from the command line:**

```powershell
uv run python scripts/search.py "minimum plot size for a TOD project"
uv run python scripts/search.py "what can I build here" --lat 28.6328 --lon 77.2197
uv run python scripts/show_chunk.py MPD47_GAZETTE_EN:4.2.1:0
```

**Tests:**

```powershell
uv run pytest                      # 693
uv run pytest -m "not needs_data"  # 655, the ones needing no built data
```

**Lint:**

```powershell
uv run ruff check .
uv run ruff check --fix .
```

Three rules only — `F` (pyflakes: unused imports, undefined names), `E9` (syntax errors)
and `I` (import order) — configured in `pyproject.toml`. `ruff format` is deliberately
never run: it would reflow the long explanatory docstrings that are most of this
repository's teaching value. See D-080.

### Windows helper scripts

Three PowerShell scripts in `scripts/` wrap the commands above. Each one has
`Get-Help`-style documentation at the top of the file.

If PowerShell refuses to run them, it is the execution policy, not the script. Use this
form, which applies the bypass to that one invocation and changes nothing on the machine:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\rebuild_all.ps1 -DryRun
```

| Script | What it does |
| --- | --- |
| `rebuild_all.ps1` | The whole pipeline in order: `01_check_sources`, `02_extract`, `build_chapter_map`, `03_chunk`, `04_tag_zones`, `05_build_index`. Stops at the first failure, because every step reads what the one before wrote. Prints the total time. |
| `dev.ps1` | Opens two new PowerShell windows, one running the backend and one the Vite dev server, and tells you to open `http://localhost:5173`. |
| `check.ps1` | Runs ruff, pytest and the frontend build, then prints one pass/fail summary. All three run even if an earlier one fails. Exit code 0 only if everything passed. |

```powershell
# rebuild everything from the PDFs (5-10 minutes; most of it is embedding 653 chunks)
powershell -ExecutionPolicy Bypass -File scripts\rebuild_all.ps1

# print the steps without running any of them
powershell -ExecutionPolicy Bypass -File scripts\rebuild_all.ps1 -DryRun

# re-download the DDA map layers as well
powershell -ExecutionPolicy Bypass -File scripts\rebuild_all.ps1 -RefreshLayers

# start both servers
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1

# start both servers with the Verify tab and /api/dev/eval/ enabled
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 -Verify

# lint + tests + web build, with one summary at the end
powershell -ExecutionPolicy Bypass -File scripts\check.ps1

# the same, but only the tests that need no built data, and no web build
powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -NoData -SkipWeb
```

Two steps in `rebuild_all.ps1` are conditional, because both hit the network and neither
belongs in a routine rebuild. `06_fetch_layers` runs only when `data/layers/dda` has no
GeoJSON in it, or when `-RefreshLayers` is passed. `build_gazetteer` runs only when
`data/gazetteer/metro_stations.json` is missing, and **a failure there is a warning
rather than an error** — an absent gazetteer is a supported state and `app/geocode.py`
falls back to Nominatim (D-074). Any other failure stops the run.

`check.ps1` runs the same three checks as CI, in the same order.

### Configuration

Everything is configured through `.env`, and every variable is optional: the default in
`app/config.py` applies when one is unset, and a value that will not parse falls back to
that default rather than stopping the server. `.env.example` documents all of them with
their defaults; the ones worth knowing about:

| Variable | Default | What it does |
| --- | --- | --- |
| `LLM_PROVIDER` | `anthropic` | Which service answers: `anthropic` or `groq`. See [Using Groq](#using-groq). |
| `ANTHROPIC_API_KEY` | none | Used when the provider is `anthropic`. Without a usable key for the configured provider the app runs in search-only mode. |
| `GROQ_API_KEY` | none | Used when the provider is `groq`. Keys start with `gsk_`. |
| `LLM_MODEL` | follows the provider | `claude-haiku-5-5` on Anthropic, `openai/gpt-oss-120b` on Groq. Small models, because the job is short, extractive and bounded by the retrieved sources. Override to try a larger one without a code change. |
| `LLM_MIN_INTERVAL_S` | `0` | The smallest gap between two LLM calls. 0 for the interactive app; a batch run sets its own to stay inside a requests-per-minute limit. |
| `ZONEWISE_DEV` | off | Enables the dev-only question verification screen. Never set it in production. |
| `ABSTAIN_SIGNAL` | `dense_cosine` | Which score decides retrieval was too weak to ask the model: `dense_cosine` or `rerank_score`. |
| `ABSTAIN_THRESHOLD` | provisional | The cut-off for that signal. See [Evaluation](#evaluation). |
| `USE_RERANKER` | off | Rerank the top 20 with a cross-encoder after fusion. |
| `RATE_LIMIT_PER_DAY` | 300 | The cap that stands between a bug and an unbounded bill. |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated list of browser origins allowed to call the API. |

### Using Groq

Groq serves open-weights models through an endpoint that speaks the OpenAI
chat-completions API, and it has a free tier — which is what makes a live run of this
project possible without an Anthropic bill. Three lines in `.env`:

```ini
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
LLM_MODEL=openai/gpt-oss-120b
```

Then check it before trusting it:

```powershell
uv run python -m app.llm
```

That lists the models the key may use, says whether `LLM_MODEL` is among them, sends one
plain ping and one tool-call ping, and prints
`ZoneWise online (groq/openai/gpt-oss-120b, tools OK)` or the exact error.
`GET /api/health` reports `provider` and `model` — never a key.

`app/llm.py` translates in both directions, so nothing else in the project knows which
provider is in use: the system prompt, the messages, the tool definitions, the tool
calls and the tool results go out in OpenAI format and the completion comes back as the
Anthropic-shaped blocks `app/answer.py` and `app/agent.py` already read.
`openai/gpt-oss-120b` is a **reasoning** model, sent `reasoning_effort=low`; its chain of
thought arrives in a separate field that is never read, so reasoning text cannot reach an
answer, a citation or the request log (D-082).

**The free-tier limits.** Groq publishes them per model and the console at
[console.groq.com/settings/limits](https://console.groq.com/settings/limits) shows the
exact numbers for your account — that page is the authority, not this table. What the
response headers reported for `openai/gpt-oss-120b` on 20 October 2026:

| Limit | Observed in the headers |
| --- | --- |
| Requests | `x-ratelimit-limit-requests: 1000` a day |
| Tokens | `x-ratelimit-limit-tokens: 8000` a minute |
| Requests a minute | not in the headers; 30 on the published free tier, which is why `LLM_MIN_INTERVAL_S=2.5` is enough for a batch run |
| Tokens a day | not in the headers; see the console |

A 429 is retried up to four times with exponential backoff, honouring `retry-after` when
Groq sends one, and the rate-limit headers are logged whenever they arrive.

**Retrieval metrics do not depend on the LLM.** `recall@k` and `MRR` score which clauses
come back from hybrid search for a question; no model is called to compute them, and
`eval/run_eval.py` makes no API call at all. Changing the provider or the model changes
answer quality, latency and cost, and changes **nothing** in
[Evaluation](#evaluation). What the provider does affect is everything downstream of
retrieval: the written answer, whether the citation check passes, and the two abstention
routes that need a model (`model_abstained` and `citation_check_failed`).

### API

| Endpoint | Key needed | What it does |
| --- | --- | --- |
| `GET /api/health` | no | what is loaded, and whether answers are possible |
| `GET /api/zones?lat=&lon=` | no | which planning zones contain a point |
| `GET /api/layers/{name}` | no | one map layer as simplified GeoJSON |
| `GET /api/chunks/{chunk_id}` | no | one clause in full |
| `POST /api/search` | no | retrieval results |
| `POST /api/ask` | **yes** | a cited answer about a point |
| `POST /api/agent` | **yes** | a cited answer about a place named in the question |

The two answering endpoints are rate limited (10 per minute per address, 300 a day
overall) and return 503 **with the retrieved clauses included** when the configured
provider has no usable key.

---

## Evaluation

**Retrieval was scored on 23 October 2026 against 57 questions that a person verified**, with `eval/run_eval.py`; the full report is [eval/results/20261023_004654.md](eval/results/20261023_004654.md). The set has 49 answerable questions (25 with a clicked point, 24 without) and 8 that should be refused. Each is judged on whether the right clause is in the top 1, 3 or 5 results (recall@k) and by mean reciprocal rank (MRR), with a bootstrap 95% confidence interval over 1,000 resamples of the questions. No LLM is called to compute any of it.

| configuration | n | recall@1 | recall@3 | recall@5 (95% CI) | MRR |
| --- | --- | --- | --- | --- | --- |
| dense (embeddings only) | 49 | 0.265 | 0.408 | 0.612 [0.489, 0.755] | 0.379 |
| BM25 (keywords only) | 49 | 0.204 | 0.429 | 0.490 [0.347, 0.633] | 0.311 |
| hybrid (fused) | 49 | 0.286 | 0.490 | 0.551 [0.408, 0.694] | 0.389 |
| **hybrid + location** | 49 | 0.347 | 0.592 | 0.714 [0.592, 0.837] | 0.486 |
| hybrid + location + rerank | 49 | 0.449 | 0.714 | 0.776 [0.653, 0.878] | 0.574 |

How to read it, honestly:

- **The location step helps on the questions it is meant for.** On the 25 questions that carry a point, hybrid + location minus plain hybrid is **+0.320** in recall@5, with a paired 95% interval of **[+0.120, +0.520]**, which excludes zero. On recall@1 (+0.120) and recall@3 (+0.200) the intervals include zero, so 25 questions are too few to say.
- **Plain hybrid did not beat dense alone on this set.** Their intervals overlap almost entirely; fusing the two is not shown to help here, and the project's claim rests on the location step, not on fusion.
- **The reranker looks better and costs 2.4 s a query** (0.031 s without). Its recall@5 interval overlaps the one above it, so whether it is worth the time is still an open decision (it stays off).
- **No retrieval score separates unanswerable questions from answerable ones cleanly.** The sweep in the report shows heavy overlap: a cut-off of 0.6769 on the dense cosine catches 62% of the 8 should-abstain questions but wrongly refuses 16% of the answerable ones. The configured abstention threshold stays provisional (D-071) and is a cost guard, not a correctness guard.
- **The set is small and its origin matters.** The questions were drafted by an AI (Claude Code) from the same chunks the retriever searches, then each was checked by a person in the Verify screen: 57 accepted, 3 rejected. Verification reduces the risk that the questions flatter the retriever; it does not remove it, and 49 questions give wide intervals. Quote the interval and `n` with any number.
- **Written answers are not yet scored.** `eval/answer_eval.py` (D-116, D-117) scores the answering layer against the same labels, with Wilson intervals, but no completed run is recorded in the repository; its outputs are not part of this table. What exists today for answer quality is a human reading of 17 real answers ([Known limitations of the answers](#known-limitations-of-the-answers)).

```powershell
uv run python eval/run_eval.py          # retrieval, no API key, no network; writes eval/results/<timestamp>.md
```

**Verifying questions** is done in a dev-only **Verify** tab (start the backend with `ZONEWISE_DEV=1`): one question at a time with its expected clause in full, the point on a small map, the current top 5 clickable to mark expected or acceptable, a live warning if the rewrite copies four consecutive words from its own answer, and keyboard shortcuts. [eval/README.md](eval/README.md) has the exact steps.

---

## Limitations

- **The evaluation is small**: 49 answerable questions, so the intervals are wide (see
  [Evaluation](#evaluation)).
- **Six DDA explainer PDFs are not indexed.** They are scanned images with no text
  layer; OCR is a separate decision that has not been taken.
- **One NGT order could not be downloaded** — the source URL 404s. It is listed in
  `data/sources.csv` with `include=no` so the gap is visible.
- **Planning zone A is missing from DDA's layer.** Their zone layer ships 16 polygons
  where the plan's own section 1.7.2 lists 17; the absent one is the Walled City. A
  point there returns no zone letter rather than a guessed one.
- **Zone boundaries are approximate.** They come from a web GIS service, not from a
  survey, and should never be used to decide where a legal boundary runs.
- **Zone O and the Ridge can boost, but neither exclude nor expand the query.** MPD-2047
  has a policy section for neither, so questions about them work through mentions only
  (D-024, D-037, D-069). Since D-086 their zone words are not appended to the query
  either: with no chapter to aim at they name a *place*, and a question about something
  else gets half replaced by one about the floodplain. That fixed a measured miss and
  cost something — a question whose subject *is* the place now does worse, which
  `reports/diagnosis_fuel_station.md` § 5 measures.
- **English only.** The gazette's Hindi half is skipped at extraction, so the whole
  corpus is English and **a question asked in Hindi is not supported**: nothing in the
  index can match it, and the honest outcome is a refusal.
- **The abstention threshold is provisional** (D-071), and the honest finding behind it
  is that no single retrieval score separates the unanswerable questions from the
  answerable ones cleanly. The configured value only catches a total retrieval failure;
  what stands between an unanswerable question and a confident wrong answer is still the
  model's own refusal rule and the citation check behind it.
- **The citation check is structural, not semantic.** It proves every sentence names a
  source that was really supplied; it cannot prove the clause *says* the sentence. The
  live runs show what that costs: at P_RIDGE the model assembles a confident "most
  construction is prohibited" out of clauses none of which says it, and passes every
  check there is (D-085, D-088).
- **Retrieval is evaluated, answers are not.** Whether a cited clause really supports
  the sentence citing it is checked by a second model call and read by hand for 17
  answers, but not yet scored over the verified questions (`eval/answer_eval.py`).
- **The metro station gazetteer is not in this repository.** `scripts/build_gazetteer.py`
  builds it in one Overpass request; until it is run, geocoding uses Nominatim for every
  query, which works (D-074).
- **The Docker image has not been built.** Still true of the rewritten, code-only one:
  its paths, its `.dockerignore`, the two python snippets it embeds and the dozen facts
  the deployment turns on were each verified another way, including by tests, but the
  build itself needs a container registry this was not able to reach (D-079, D-115).
  The first real build is the GitHub Actions run in `docs/DEPLOY.md` step C.

### Known limitations of the answers

The 23 answers of the third live run were read one by one on 21 October 2026
([reports/manual_checks.md](reports/manual_checks.md), Phase C): of 17 answers, 8 were
right, 4 thin, 5 wrong. These are the faults that read found, in plain terms. Most are
not fixed; they are known.

- **A table that runs across a page break can lose its header row**, and a merged cell
  shows its value only in the row it starts in. The chunk still has the numbers; what it
  can lack is the label above them.
- **The model can misread a table.** It has skipped a row — giving FAR 350 for plots up
  to 250 sqm where clause 7.2.1 gives 350 up to 100 sqm and 300 above that (demo-14) —
  and misread a column label, calling an 18 m minimum road width a "rear setback"
  (demo-06).
- **In a court order, the model can credit a party's request to the court.** One answer
  said the Delhi High Court had ordered demolition where the cited text says the
  petitioner asked for it (demo-03).
- **A clause that only mentions a zone is boosted at that zone's points, and its rules
  can then be applied to the wrong zone.** Clause 3.1.2 is tagged `ridge` because it
  mentions a Ridge-Yamuna cycling connector, so at a Ridge point the floodplain's rules
  were applied to the Ridge (demo-07). The claim check does not catch this: every
  sentence really is stated by the clause it cites, and the clause is simply about
  somewhere else.
- **Answers can carry side facts, or quote the highest figure across uses.** One answer
  gave 70% ground coverage, which is the figure for godowns, where the question was
  about housing at 15% (demo-05); another presented a FAR from the regeneration section
  as a general rule (demo-13).
- **The claim check is a guard, not a proof.** It drops a sentence its own clause does
  not state (`SUPPORT_CHECK=enforce`, D-103), but a sentence it rates "partly" is kept,
  so a wrong figure or a dropped condition survives it. It is also a model checking a
  model.
- **Free-tier rate limits make answers slow.** On Groq's free tier the tokens-a-minute
  bucket, not the model, sets the pace: a run's first question answers in a few seconds
  and later ones can take much longer.
- **The model is not fully consistent.** The same question, retrieval and prompt can be
  answered in one run and declined in the next (demo-12).
- **Ridge questions are the least reliable.**
- **A question naming a zone the point is outside of may not retrieve that zone's
  rules.** Since the corpus changed, clause 3.1.2 falls outside the top 5 at ITO and at
  `P_TOD`; the location note still appears.
- **The figures instruction reduces misread figures; it does not eliminate them**
  (demo-06).
- **Not legal advice.** ZoneWise reports what the published documents say, with the
  clause and page behind every sentence. Read the clause, and check with DDA before
  acting on any of it.

---

## Deploying it

> **Status: planned, not carried out.** The target is Azure App Service for Containers. The
> image has never been built and nothing is deployed; everything below is the runbook for
> doing it.

One container: FastAPI serves the API and the built frontend on one port, with the
embedding model's weights baked into the image. No database, no second service.

**The data is not in the image and not in the repository.** The source PDFs are
gitignored and the DDA map layers have no stated licence, so the chunks, the indexes and
the layers travel as a zip: you build it on your laptop, put it in private storage, and
the container downloads and verifies it at startup (D-112, D-114).

```powershell
# 1. on the laptop: pack the runtime data and note its SHA-256
uv run python scripts\make_data_bundle.py

# 2. on GitHub: Actions -> Image -> Run workflow
#    pushes ghcr.io/<owner>/zonewise:latest and :<short sha>

# 3. anywhere with Docker, including an Azure Web App:
docker run -p 8000:8000 -e GROQ_API_KEY=gsk_... `
  -e DATA_BUNDLE_URL='https://...?sig=...' -e DATA_BUNDLE_SHA256=81e9... `
  ghcr.io/<owner>/zonewise:latest
```

[**docs/DEPLOY.md**](docs/DEPLOY.md) is the full walkthrough for someone who has not done
this before: **Azure App Service for Containers** (Linux, Basic B1, about 13 USD a month
from the student credit) with the exact portal clicks, the storage account and the
read-only SAS link, the GitHub Actions run, every app setting and what it is for, what to
look for in the log stream, Azure Container Apps and a plain Docker host as the
alternatives, where the logs live, what the rate limits protect, and a **cost-safety
checklist**.

The app is useful with no API key at all: five of the seven endpoints need none, so a
deployment without one is a working map, zone lookup and clause search.

## Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push: `uv sync
--frozen`, then the Python tests, then `npm ci` and the frontend build.

A runner has no `data/` — the PDFs are 109 MB, the indexes are generated, and the DDA
layers have no stated licence — so the 38 tests that need them are marked `needs_data`
and CI runs `pytest -m "not needs_data"`. **655 of the 693 tests run with no data at
all**, which was proved by moving the data aside and running them, not by reasoning about
it. A second CI step asserts the marked set is non-empty, so a marker going missing is a
named failure rather than a surprise.

```powershell
uv run pytest                      # all 693, needs the built data
uv run pytest -m "not needs_data"  # the 655 CI runs
```

## Where things live

See the *Project structure* table under *Start here* above. In one line: `app/` is the
logic, `scripts/` runs it, `web/` is the interface, `tests/` proves it, `eval/` measures it, and
`data/` holds the documents and everything generated from them.

## Tech stack

| Layer | Choice | Why |
| --- | --- | --- |
| Language | Python 3.12, managed with uv | one tool for the version and the dependencies |
| PDF | PyMuPDF | fast, and reads tables well enough to keep their shape |
| Embeddings | fastembed, BAAI/bge-small-en-v1.5 | 384 dimensions, runs on a laptop CPU, no API |
| Keyword search | rank_bm25 | exact matching on clause numbers and figures |
| Vector store | Chroma, local and persistent | no server to run |
| Fusion | reciprocal rank fusion, k = 60 | combines rank orders, which are comparable; scores are not |
| Geo | GeoPandas, Shapely, pyproj | areas in EPSG:32643, stored as EPSG:4326 |
| LLM | Groq (`openai/gpt-oss-120b`, free tier) or the Anthropic API, through one wrapper | one door, so a fake client can stand in for tests |
| API | FastAPI | typed request bodies and generated docs |
| Frontend | React + Vite + react-leaflet | plain JavaScript, six dependencies, no UI framework |
| Lint | ruff, with F, E9 and I only | catches real errors and import order; no reformatting |
| Tests | pytest | 693, all with fixtures written in the test; no key, no outside network |

No RAG or agent framework is used. The chunking, the hybrid search, the fusion, the
citation validation and the agent loop are all written here, so every step is visible
and testable. See `DECISIONS.md` D-003.
