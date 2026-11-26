# Cleanup audit

Written on 26 November 2026 for the course submission. The goal of the cleanup is to
make the repository easy to read, set up and demonstrate **without changing how the
system behaves**: no retrieval, prompt, threshold, model setting, API response shape or
UI change. This file is the working log. Task 1 wrote the baseline below; each later task
appends its findings under [Findings by task](#findings-by-task).

---

## 1. Baseline (Task 1, before any change)

| Item | Result |
| --- | --- |
| Branch | `main`, tracking `origin/main` (`https://github.com/dhruv-ship-it/delhi-plan-rag.git`) |
| HEAD | `4857d30` "Verify 57 evaluation questions and record the final retrieval evaluation" |
| Commits | 101 |
| Unpushed commits | **0** (measured against the local `origin/main` ref; no network call was made, so this is as of the last fetch) |
| Tags | `v1.0-rc1` (present), `v1.0-rc2` (present). `submission-v1` does not exist yet; Task 8 creates it |
| Working tree | clean except 3 untracked files in `eval/results/`: `DRYRUN_answers_20261023_010035.json`, `DRYRUN_answers_20261023_010035.md`, `answer_eval_state.json`. They are output of the answer-level evaluation (`eval/answer_eval.py`), not mine; **left untouched and not committed** (see "Needs a decision") |
| Local-only exclusions | `notes/` is listed in `.git/info/exclude` (it holds `resume-facts.md`), so it can never be pushed |
| Tests | **641 collected: 640 passed, 1 skipped** (the one skip is a Windows skip). `pytest -m "not needs_data"`: 602 passed, 1 skipped, 38 deselected. The docs still say 629 and 591: **stale** |
| Ruff | `All checks passed!` |
| Web build | `npm run build` succeeds (JS 323 kB, CSS 24 kB) |
| `reports/live_answers_v3.md` | **Complete.** 23 of 23 cases, state "finished", 17 answered, 6 declined, 0 failed, 123,276 tokens over 57 calls in 2 sittings |
| `docs/PROJECT_STATUS.md` "Frozen for evaluation" | **Present** (line 13, headed "Frozen for evaluation (v1.0-rc2)"). Its content is accurate as history, but the status page around it is stale, see below |

### Current numbers (measured, for the docs to be corrected against)

| Number | Measured now | Where the docs still say otherwise |
| --- | --- | --- |
| Chunks | **653** (546 gazette, 99 FAQ, 8 court order) | PROJECT_STATUS §2 and §4: "700" |
| Pages extracted | **528** | README and PROJECT_STATUS: "560" |
| Documents indexed | **3** of 13 (`include=yes` x3, `reference` x1, `no` x9) | README structure says 4; ARCHITECTURE says "4 indexed" |
| Chunks with a `zone_primary` | 103 | PROJECT_STATUS §4: "227 tagged", a pre-D-105 figure |
| Evaluation questions | 60 drafted; **57 accepted, 3 rejected** in `questions_verified.jsonl` | README "Evaluation" and PROJECT_STATUS §3, §4: "0 verified", "results pending" |
| Eval points | 26 | correct |
| Decisions | **117** (`D-001` to `D-117`) | PROJECT_STATUS §4: "91"; "113 entries" |
| Tests | 641 | "629" in README, CLAUDE.md, PROJECT_STATUS |

The biggest reader-facing inconsistency: README and PROJECT_STATUS still say the
evaluation questions are unverified and publish no retrieval numbers, but commit
`4857d30` verified 57 questions and recorded the final retrieval evaluation
(`eval/results/20261023_004654.md`). Task 7 reconciles this.

---

## Findings by task

(Later tasks append below.)
### Task 2: secrets and tracked files

**Result: no real key anywhere in the working tree or in git history.**

- Patterns scanned: `gsk_` + 20 or more characters, `sk-ant-`, `AIza`, `ghp_`,
  `github_pat_`, `AKIA`, Azure `AccountKey=`, SAS `sig=`, PEM private-key headers.
  Scanned the working tree (excluding `.venv`, `node_modules`, caches, `data/index`) and
  the tree of **all 101 commits** with `git grep`, plus `git log -G` over every patch.
  The pattern was self-tested against synthetic keys first, so a miss is not a broken
  regex. **0 matches.**
- `.env` was never committed. The only `.env*` file ever in history is `.env.example`,
  which holds placeholders.
- The real key lives only in the gitignored local `.env`.
- The 10 largest blobs in history: four versions of `uv.lock` (about 0.7 MB each) and six
  versions of `DECISIONS.md` (0.3 MB each). Nothing binary, nothing sensitive; `.git` is
  11 MB.
- Nothing tracked that should not be: no `data/raw`, `data/processed`, `data/index`,
  `data/logs`, `.venv`, `node_modules`, `web/dist`, `__pycache__`, editor or temp files.
  Nothing needed `git rm --cached`.
- `.gitignore` hardened with explicit entries (nothing changes for already-ignored files):
  `.pytest_cache/`, `.ruff_cache/`, `.env.*` (with `!.env.example`), editor folders and
  swap files.

(Later tasks append below.)

### Task 3: dead code

Method: every top-level function, class, module-level constant and public method in
`app/` and `scripts/` (915 definitions) was checked twice for references in `app/`,
`scripts/`, `tests/`, `eval/` and `web/src`: once by whole-word text match, once by
Python `ast` so a name that only appears in a comment, docstring or string does not count
as used.

**Deleted (5 constants, each with zero references anywhere; no behaviour change):**

| Where | What | Why it was dead |
| --- | --- | --- |
| `app/answer.py` | `ABSTAIN_REASONS` | A tuple of the five reason strings; nothing iterated it. The five constants it listed stay |
| `app/config.py` | `PROVISIONAL_RERANK_THRESHOLD` | The value (-10.2377) is recorded in `.env.example`; the scale warning was kept as a comment above the abstention settings |
| `app/spatial.py` | `ZONE_KEYS` | A list of the keys `get_zones` returns; never read |
| `scripts/09_draft_questions.py` | `NGT` | The NGT report left the index in D-105; no question uses it |
| `scripts/live_run.py` | `GROUP_LETTERS` | A stale duplicate of the group labels that are written as literals further down the same file; its explanation of the group letters was folded into the `PROBE_GROUP` comment |

**Kept, and why (these look unused but are not):**

- `app/indexing.py: embed_query` has no caller in Python, but the Dockerfile runs
  `from app.indexing import embed_query; embed_query('warmup')` at build time and
  `tests/test_deploy_files.py` pins it.
- Eight functions in `app/api.py` have no direct caller: `add_security_headers`,
  `validation_message`, `health`, `search_endpoint`, `agent` and the four `dev_*`
  handlers. They are registered by FastAPI decorators (route, middleware, exception
  handler), so the framework calls them.

**Listed, not deleted (used only by tests; deleting would change the test suite):**

- `app/data_bootstrap.py: data_present` (6 test references)
- `app/llm.py: tool_use_response` (34 test references; the helper that builds a scripted
  tool-call reply for `FakeLLM`)
- `app/llm.py: FakeLLM.call_count`, `FakeLLM.last_prompt` (10 test references each)
- `app/rerank.py: supported_models` (3 test references)

**Nothing found for:** stale TODO / FIXME / XXX / HACK markers (0), commented-out code
(0 in Python, 0 in `web/src`), `breakpoint()` / `pdb` / `console.log` (0), hard-coded
absolute paths (0).

**Debug prints:** `print()` appears in exactly one module under `app/`: `app/llm.py`, in
`check_groq()` and `check_anthropic()`. That is the `uv run python -m app.llm` connection
check documented in the README, so it is a feature, not leftover debugging.

**Personal details:** no email address, phone number or machine path in code. The name
"Dhruv" appears in three code comments and in the GitHub owner name `dhruv-ship-it`
(which is already public through the repository URL and the commit author). Left as is.

**Frontend:** all five dependencies are used; no component is unreferenced.

### Task 4: layout

Decision record: D-118.

**Moved with `git mv` (18 files, history preserved):**

- To `scripts/analysis/` (7): `audit_chunks.py`, `check_geocoding.py`,
  `classify_citation_failures.py`, `compare_plan_versions.py`, `day2_queries.py`,
  `day3_location_compare.py`, `diagnose_fuel_station.py`.
- To `reports/archive/` (11): `live_answers_v1.md`, `live_answers_v2.md`,
  `live_run_state.json`, `live_run_state_v2.json`, `day2_queries.md`,
  `day3_location_compare.md`, `day3_location_compare_v2.md`, `location_compare_v3.md`,
  `location_compare_v4.md`, `overnight_run.md`, `night2_run.md`.

**Kept in `scripts/` on purpose:** `tune_abstention.py` and `remap_eval_ids.py` (the
evaluation's tools), `live_run.py` (real-model runs, with tests), `summarize_logs.py` (an
operations tool), `make_data_bundle.py` (deployment), `search.py` and `show_chunk.py`
(documented in the README). `show_page.py` is referenced by nothing; it is a small
page-text inspector, so it stayed next to `show_chunk.py` rather than being deleted (see
"Needs a decision").

**References updated:** 112 exact path strings in code, docs, tests, `DECISIONS.md` and
report text; 12 relative markdown links. Link check before and after: 84 links, 0 broken
→ 92 links, 0 broken. `scripts/live_run.py` and `classify_citation_failures.py` default
to the v1 state and report files, so those defaults now point into `reports/archive/`.
The four moved scripts that put the repository root on `sys.path` now use `parents[2]`.
All seven moved scripts start (`--help`) as before.

**`reports/README.md`:** `location_compare_v5.md` was never listed. It is now Current;
v4 moved to Superseded (the README's own rule: a new version moves the old one down).
Also listed for the first time: `manual_checks.md`, `freeze_v1.0-rc1.md` and the three
`live_run_state_fix1*.json` files.

**Stray files removed:** six `.gitkeep` files in folders that already hold tracked files
(`data/layers`, `data/reference`, `eval`, `reports`, `tests`, `web`). No temp or editor
files were tracked.

**Found, not fixed:** `scripts/analysis/compare_plan_versions.py` needs
`MPD47_PUBLICATION_EN` pages in `pages.jsonl`; that document is no longer indexed, so it
exits with its own "Need pages for both ..." message. Same behaviour as before the move.
It is a finished one-off, kept as a record of how the duplicate was ruled out.

### Task 5: fresh-clone setup

Decision record: D-119.

**5a. `scripts/download_sources.py`** (logic in `app/download.py`, 20 tests in
`tests/test_download.py`, none touching the network). Covers the three `include=yes` rows and the one
`include=reference` row:

| doc_id | URL type | Behaviour |
| --- | --- | --- |
| `MPD47_GAZETTE_EN` | direct PDF, dda.gov.in | downloaded |
| `MPD47_FAQ` | direct PDF, dda.gov.in | downloaded |
| `DHC_YAMUNA_20240708` | web page, indiankanoon.org | exact manual steps printed |
| `MPD47_LANDUSE_PLAN` (`reference`) | direct PDF, dda.gov.in | downloaded into `data/reference/` |

- `--dry-run` verified, against `data/raw/` (reports all three present, exit 0) and against
  an empty folder (2 would download, 1 manual, nothing written).
- **The one real download failed.** `MPD47_FAQ` from dda.gov.in: `SSLError`,
  `CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate`. The script handled it
  as designed (one clear sentence, nothing left in the folder, browser fallback printed).
  No second attempt was made, because the network allowance was spent. The success path was
  therefore verified over a real HTTP stack on loopback instead (the real FAQ PDF served from
  127.0.0.1: 466,531 bytes, byte-identical; HTML under a `.pdf` name refused; 404 refused;
  closed port handled). **Not seen: the real dda.gov.in download succeeding.** See "Needs a
  decision".

**5b. Missing-data startup message.** `scripts/serve.py` already refused to start without
the index or layers, but it checked only two files and said "run 05_build_index.py", which
is wrong on a fresh clone (the chunks do not exist yet). It now uses the existing
`missing_runtime_data()` (chunks, keyword index, vector index, layers), prints one message
from the new `describe_missing_data()` naming each missing piece and pointing at
`docs/SETUP.md`, and exits 1. Two tests added.

**5c. `docs/SETUP.md`** written: prerequisites, clone, `uv sync`, `.env`, source download,
the data build (time and downloads per script), web build, run, tests, development mode,
troubleshooting (Groq 429, port in use, execution policy, the missing-data message, the TLS
failure, and more) and macOS/Linux notes. The macOS/Linux section has not been run on those
systems, and says so.

**5d. Walkthrough of a fresh clone.** `git clone` of this repository (from the local path, so
it carried the unpushed commits and used no network) into `D:\projects\zwc`, then
`docs/SETUP.md` followed step by step. Results:

| SETUP step | Result in the clone |
| --- | --- |
| 2. `uv sync` | works (run with `--offline`, from the warm cache, in about 10 s) |
| 2. `00_check_setup.py` | `Setup OK` |
| 3. `Copy-Item .env.example .env` | works |
| 4. `download_sources.py --dry-run` | 3 would download, 1 manual; writes nothing |
| 4. `01_check_sources.py` | **failed until the reference PDF was present** (finding 1), then `OK` |
| 5. `rebuild_all.ps1 -DryRun` | **crashed** (finding 2), then worked |
| 5. `02_extract`, `build_chapter_map`, `03_chunk`, `04_tag_zones` | all exit 0 in 68 s; **`pages.jsonl` (528 lines) and `chunks.jsonl` (653 lines) are byte-identical to this repository's** (matching SHA-256) |
| 6. `npm ci` + `npm run build` | works (offline, from the npm cache); the built asset hashes match this repository's |
| `pytest -m "not needs_data"` | **621 passed, 4 skipped, 38 deselected**; ruff clean |
| 7. `serve.py` with no data | prints the new missing-data message, exit 1 |

**Findings, all fixed:**

1. **`01_check_sources.py` requires the `include=reference` land-use plan**
   (`data/reference/MPD47_LANDUSE_PLAN.pdf`, 17 MB, never indexed), so a clone that had
   downloaded everything the docs mentioned still failed at the first step of
   `rebuild_all.ps1`. `download_sources.py` now fetches reference rows into
   `data/reference/` too (D-119) and SETUP says so. The check itself was not changed.
2. **`rebuild_all.ps1` and `dev.ps1` crashed on a fresh clone** with "The property 'Count'
   cannot be found on this object": under `Set-StrictMode`, `(Get-ChildItem ...).Count` throws
   when the folder has no `.geojson` files. It never showed on the author's machine because
   the layers exist there. Fixed with `@(...)` in both files; `check.ps1` already wrapped its
   arrays.
3. **`import anthropic` failed** in a first clone made 160 characters deep: one of that
   package's file names is long enough to pass Windows' 260-character path limit, so the file
   was not created. A SETUP troubleshooting row now says to clone near the drive root.
4. `00_check_setup.py` still said ".env ... expected until Day 4"; it now points at SETUP.

**Not verified:** step 5's `05_build_index` and `06_fetch_layers` (they download a ~130 MB model
and the DDA layers, which the network allowance did not cover); `uv sync` and `npm ci` were run
offline from their caches, so the real downloads from PyPI and npm were not exercised; the
`git clone` of the GitHub URL in SETUP was replaced by a local clone; macOS and Linux.

**Host conditions found while doing this (not repository problems):** the system drive `C:`
had **about 70 MB free** of 200 GB, and Windows was low on memory (about 1 GB physical free,
under 1 GB of commit headroom at worst). That made 28 tests fail with ONNX `bad allocation`
during one run; the same code passed 662 tests once memory eased. This is a demo-day risk
(Task 6 adds both checks to `preflight.py`).

### Task 6: demo-day tooling

Decision record: D-120.

**6a. `scripts/preflight.py`** (logic in `app/preflight.py`, 30 tests in
`tests/test_preflight.py`, none touching the network or a key). Eleven checks, PASS / FAIL /
WARN / SKIP, the fix command under every failure, exit 1 only on FAIL; `--no-llm` skips the
one Groq request. Run on this machine with `--no-llm`: `READY for the demo`, 8 PASS,
2 WARN (free space on `C:` 1.9 GB; free memory about 1.5 GB), 1 SKIP. The key is never
printed (only "a key in the right format is set") and error text is scrubbed of it (tested).
The Groq ping itself was **not** run here; it is run once, in Task 8.

**6b. Single-window mode confirmed.** `serve.py` started with the built app: `/api/health`
returned `status: ok, chunks: 653, layers: 7`; `GET /` returned 200 with the app's root
element; the JS bundle and CSS were served (323,068 bytes of JS) from the same port. The
server's only child processes were `conhost.exe` and `python.exe`: no Node process.
(Removing Node from `PATH` could not be demonstrated: PowerShell kept resolving `node` after
its directory was removed, so the claim rests on there being no Node process and on `serve.py`
containing no call to it.)

**6c. `docs/DEMO.md` "Demo day" section** added (and linked from the top of the file and from
"Before you start"): before class (do not change anything; make room; network and a hotspot;
preflight; start `serve.py`; exactly one warm-up question; do not spend Groq's daily tokens;
screenshots), the demo itself, and a table of fallbacks (search-only mode when Groq fails or
rate-limits, no tiles, no build, out of memory, port in use, screenshots). Token figures are
the measured ones from D-117 (about 4,200 per map answer, 8,600 per agent answer). Rehearsing
in search-only mode costs nothing and was verified: `GROQ_API_KEY=off` in the environment
overrides `.env` (`llm_available` turns False) without editing any file.

**Not done, needs Dhruv:** the screenshots the fallback relies on. No browser capture was
possible here and none exist in the repository.

**Host conditions this section is written around:** see the end of 5d (`C:` nearly full,
memory pressure that failed 28 tests in one run).

### Task 7: documentation for readers

**7a. `README.md`.** A new *Start here* section sits above the existing detail: what it is (three
sentences), why it is a GenAI project (a table naming each technique, the file and the
functions), a quick start that links `docs/SETUP.md`, a project-structure table, a
documentation index, a Team section with `<Name 1>`, `<Name 2>`, `<Name 3>` placeholders,
limitations, and the not-legal-advice note. The rest was reconciled with the repository:

- **The evaluation section was rewritten.** It said "results pending a verified question
  set", but 57 questions were verified on 23 October and `eval/results/20261023_004654.md`
  exists. It now shows the five main configurations with their intervals, the paired
  location-step result (+0.320 recall@5, interval [+0.120, +0.520]), the finding that plain
  hybrid did not beat dense alone on this set, the reranker's cost, and the caveats (small
  set, questions drafted by an AI then verified). The numbers were copied from the results
  file, not recomputed.
- Stale figures fixed: 560 pages to 528, "11,126 tokens" to 10,450 terms (measured from the
  BM25 index), 629 and 591 tests to 693 and 655 (measured with `--collect-only`), and the
  limitation "no published evaluation numbers". The CI badge pointed at `OWNER/REPO`; it now
  points at `dhruv-ship-it/delhi-plan-rag`. The duplicate project-structure block at the
  bottom became a pointer. A note that the Azure deployment is planned, not done, sits under
  "Deploying it".
- The same count fixes were made in `CLAUDE.md`, `scripts/check.ps1` (it printed "591
  expected"), the CI workflow comment, `docs/ARCHITECTURE.md` and `docs/LEARNING_NOTES.md`.

**README commands checked** (every command in a README code block):

| Result | Commands |
| --- | --- |
| Run and working here | `search.py` (plain and with `--lat/--lon`), `show_chunk.py`, `serve.py`, `uv run pytest` (both forms), `uv run ruff check .`, `check.ps1 -NoData -SkipWeb`, `rebuild_all.ps1 -DryRun`, `eval/run_eval.py --help`, `make_data_bundle.py --help`, `preflight.py --no-llm` |
| Run and working in a fresh clone | `git clone`, `uv sync`, `Copy-Item .env.example .env`, `download_sources.py --dry-run`, `00_check_setup`, `01_check_sources`, `02_extract`, `build_chapter_map`, `03_chunk`, `04_tag_zones`, `npm ci`, `npm run build`, `serve.py` with no data (prints the new message), `rebuild_all.ps1 -DryRun`, `dev.ps1` (refuses politely) |
| Not run, and why | `05_build_index` (downloads a model and rewrites the index), `06_fetch_layers` and `rebuild_all.ps1 -RefreshLayers` (network), `07_test_points`, `08_eval_points`, `09_draft_questions` (each rewrites a committed data file; `09` overwrites `eval/questions_draft.jsonl`, which the README now says), `dev.ps1` and `npm run dev` (open servers; the script exists in `package.json`), `uv run python -m app.llm` (several Groq requests; the one allowed ping goes to the preflight in Task 8), `docker run` (the image has never been built) |

**7b. `docs/CODE_TOUR.md`** (about two pages): the folder map; one `/api/ask` request in 12
steps with the file and function at each; the offline pipeline in order; and a table of where
each GenAI part lives (prompt building, the LLM adapter, JSON validation, the agent loop, the
claim checker, abstention) and which test file covers it. Function names were taken from
`grep` of the code, not from memory.

**7c. `docs/PROJECT_STATUS.md`** brought up to date: the dated header, the freeze section (it was present; an update paragraph
says the evaluation has run, the open settings are undecided, nothing behavioural changed, and
the Azure deployment is planned), the test count, the component table (528 pages, 653 vectors,
the new setup helpers, deployment marked planned), section 3 (what a human has checked now
lists the 57 verified questions, Phase B and Phase C; the rows that said those had not
happened are gone; "no quotable numbers" became "what you may quote, and what not"), the key
numbers, the first known limitation, the open decisions (the reranker row now cites the verified
numbers), the manual to-do list (verify and evaluate marked done) and the document index.
`reports/README.md` lists this audit as the latest report.

### Task 8: final check

Run on the final tree, 26 November 2026:

| Check | Result |
| --- | --- |
| `uv run pytest` | **692 passed, 1 skipped** (693 tests; the skip is the Windows one) |
| `uv run ruff check .` | `All checks passed!` |
| `npm run build` | succeeds; the asset hashes match the fresh clone's build |
| `uv run python scripts/preflight.py` (with the one Groq ping) | **10 passed, 1 warning, 0 failed: READY for the demo.** The ping replied `ZoneWise online` in 1.9 s (78 tokens in, 22 out). The warning is free space on `C:` (1.3 GB) |
| `serve.py`, `GET /api/health` | `status: ok`, 653 chunks, 7 layers, `llm_available: true`, `groq` / `openai/gpt-oss-120b`, no startup errors, `dev_mode: false` |
| `serve.py`, `POST /api/search` at P_TOD | 5 results from chapter 4.2, the same five clauses as DEMO beat 1 (ranks 4 and 5 swapped, which is plausible: that beat was observed before the corpus changed in D-105); zones `D`, TOD; expanded query as the demo describes |

Network use in the whole session: one failed download attempt (`MPD47_FAQ` from dda.gov.in, TLS
verification failure), one Groq ping. Everything else, including every `uv sync` and `npm ci`,
ran from local caches. **Nothing was pushed.**

---

## Needs a decision or an action from Dhruv

1. **Your Groq key appeared in this session's tool output.** A command I ran to list `.env`
   variable names missed an indented line and printed it. The key is not in git (the secrets
   scan is clean) and was written nowhere. If the session transcript is stored or shared,
   rotate the key at <https://console.groq.com/keys>.
2. **The `C:` drive is almost full and Windows was short of memory.** `C:` had about 70 MB free
   at its worst (1.3 GB at the last check) and 1 GB of free memory, which failed 28 tests with
   ONNX `bad allocation` in one run. On demo day this makes the model fail to load. Free several
   GB on `C:` and close other programs; `scripts/preflight.py` now checks both.
3. **Nothing has been pushed.** The 8 commits and the `submission-v1` tag are local. Until you
   push (`git push origin main`, `git push origin submission-v1`), a clone from GitHub does not
   contain `docs/SETUP.md`, `download_sources.py` or `preflight.py`, so the README's quick start
   would not work for the professor.
4. **`dda.gov.in` fails Python's TLS check on this laptop** (`unable to get local issuer
   certificate`). The download script therefore cannot fetch the gazette, the FAQ or the land-use
   plan here; SETUP says to download them in a browser. A `--insecure` flag would make it work
   and weaken the check; I did not add one (D-119). The real success path against dda.gov.in has
   not been seen.
5. **`01_check_sources.py` requires the land-use plan** (`include=reference`, never indexed) and
   `rebuild_all.ps1` stops there. I made the download script fetch it rather than change the
   check. If you would rather the check treated `reference` as optional, that is a one-line
   change to `app/extract.py: check_row`, but it alters a pipeline check, so it is yours to make.
6. **Demo-fallback screenshots do not exist.** The Demo day section relies on them as the last
   fallback; capture them with the server running and keep them outside the repository (or in
   `docs/screenshots/` if you want them committed).
7. **Fill in the Team section** of `README.md` (`<Name 1>`, `<Name 2>`, `<Name 3>`).
8. **Three untracked files in `eval/results/`** were left alone: `DRYRUN_answers_20261023_010035.json`,
   `.md` and `answer_eval_state.json`, the output of an unfinished answer-level evaluation. Commit
   them, delete them, or finish the run; the docs say no completed answer-level run is recorded.
9. **A leftover folder, `D:\zw_tmp`,** holds only an empty pytest directory and a uv lock file.
   A safety check refused my attempt to delete it; remove it by hand.
10. **Decisions still open, unchanged by this cleanup:** the final abstention threshold (still the
    provisional 0.5804), the reranker (off), and the four-list fusion for Zone O and the Ridge.
    They can now be decided from `eval/results/20261023_004654.md`.
11. **Not verified:** `05_build_index` and `06_fetch_layers` in a fresh clone (a model download and
    a DDA download), `uv sync` and `npm ci` against the real registries, the `git clone` of the
    GitHub URL, macOS and Linux, and the Docker image (never built).
12. **Left in place, listed for completeness:** `scripts/show_page.py` (referenced by nothing; a
    small page inspector), `scripts/analysis/compare_plan_versions.py` (needs a document that is no
    longer indexed, so it exits with its own message), and the four test-only helpers listed under
    Task 3.
