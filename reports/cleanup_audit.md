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
