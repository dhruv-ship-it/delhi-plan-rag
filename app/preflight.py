"""Checks to run before a live demo: is everything in place, and will it start?

`scripts/preflight.py` is the thin command-line wrapper. Each check here is a small
function that takes plain values (paths, numbers, a callable), so a test can give it a
temporary folder or a fake and never touch the real machine, the network or an API key.

A check returns one `Check`: PASS, FAIL (the demo will not work), WARN (it will work, with
a caveat) or SKIP (not run), plus the exact command that fixes it. Nothing here ever
prints or returns an API key.
"""

import ctypes
import json
import shutil
import socket
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.data_bootstrap import MISSING_LABELS, missing_runtime_data

PASS = "PASS"
FAIL = "FAIL"
WARN = "WARN"
SKIP = "SKIP"

#: Less free space than this on a drive and installs, logs and the page file start to fail.
DISK_FAIL_MB = 200
#: Less than this and a large build or a model download may not fit.
DISK_WARN_MB = 2048
#: Memory the app needs to load its embedding model and indexes with some headroom. Below
#: the first, the model load itself was seen to fail with "bad allocation".
MEMORY_FAIL_MB = 1024
MEMORY_WARN_MB = 2048
MEGABYTE = 1024 * 1024


@dataclass(frozen=True)
class Check:
    """The outcome of one check."""

    name: str
    status: str
    detail: str
    fix: str = ""


# --- files and data --------------------------------------------------------------


def check_env_file(root: Path) -> Check:
    """`.env` exists. Without it the app still runs, in search-only mode."""
    path = root / ".env"
    if path.is_file():
        return Check(".env file", PASS, str(path))
    return Check(
        ".env file",
        FAIL,
        "not found, so there is no API key and answers are off",
        "Copy-Item .env.example .env   then set LLM_PROVIDER=groq and GROQ_API_KEY=gsk_...",
    )


def check_llm_key(provider: str, model: str, usable: bool, forced_fake: bool) -> Check:
    """A usable key is configured for the chosen provider. The key itself is never shown."""
    if forced_fake:
        return Check(
            "LLM key",
            WARN,
            "ZONEWISE_USE_FAKE_LLM is on, so answers come from a scripted stand-in",
            "remove ZONEWISE_USE_FAKE_LLM from .env for a real demo",
        )
    if usable:
        return Check("LLM key", PASS, f"{provider}/{model}: a key in the right format is set (not shown)")
    variable = "GROQ_API_KEY=gsk_..." if provider == "groq" else "ANTHROPIC_API_KEY=sk-ant-..."
    return Check(
        "LLM key",
        FAIL,
        f"no usable {provider} key, so the app would run in search-only mode",
        f"put {variable} (and LLM_PROVIDER={provider}) in .env, then restart. Free key: https://console.groq.com/keys",
    )


def check_data(data_dir: Path, counts: Callable[[], dict[str, int]]) -> Check:
    """The chunks, keyword index and vector index exist and agree with each other."""
    missing = missing_runtime_data(data_dir)
    fix = "powershell -ExecutionPolicy Bypass -File scripts\\rebuild_all.ps1   (docs/SETUP.md, 'Build the data')"
    if missing:
        names = ", ".join(MISSING_LABELS.get(item, (item, item))[0] for item in missing)
        return Check("search index", FAIL, f"missing: {names}", fix)
    try:
        found = counts()
    except Exception as error:  # a broken pickle or database is a failed check, not a crash
        return Check("search index", FAIL, f"could not be read: {type(error).__name__}: {error}", fix)
    if len(set(found.values())) != 1 or not all(found.values()):
        detail = ", ".join(f"{name} {n}" for name, n in found.items())
        return Check("search index", FAIL, f"the three disagree ({detail})", "uv run python scripts/05_build_index.py")
    return Check("search index", PASS, f"{found['chunks']} chunks; keyword and vector indexes agree")


def check_layers(layers_dir: Path, required: Iterable[str]) -> Check:
    """Every map layer the server loads is on disk and not empty."""
    needed = list(required)
    missing = [
        name
        for name in needed
        if not (layers_dir / f"{name}.geojson").is_file()
        or (layers_dir / f"{name}.geojson").stat().st_size == 0
    ]
    if missing:
        return Check(
            "DDA map layers",
            FAIL,
            f"missing: {', '.join(missing)}",
            "uv run python scripts/06_fetch_layers.py   (needs a connection to gis.dda.org.in)",
        )
    return Check("DDA map layers", PASS, f"{len(needed)} layers in {layers_dir}")


def check_gazetteer(path: Path) -> Check:
    """The Delhi Metro station list. Optional: without it place names go to Nominatim."""
    if not path.is_file():
        return Check(
            "metro gazetteer",
            WARN,
            "missing; place names in agent questions are looked up on the internet instead",
            "uv run python scripts/build_gazetteer.py   (one request to the Overpass API)",
        )
    try:
        stations = len(json.loads(path.read_text(encoding="utf-8")).get("stations", []))
    except (OSError, ValueError, AttributeError):
        return Check("metro gazetteer", WARN, "present but unreadable", "uv run python scripts/build_gazetteer.py")
    if stations == 0:
        return Check("metro gazetteer", WARN, "present but lists no stations", "uv run python scripts/build_gazetteer.py")
    return Check("metro gazetteer", PASS, f"{stations} stations")


def check_web_dist(dist_dir: Path, src_dir: Path) -> Check:
    """The web app is built, so one server serves everything and Node is not needed."""
    index = dist_dir / "index.html"
    fix = "cd web; npm ci; npm run build; cd .."
    if not index.is_file():
        return Check("web app build", FAIL, "web/dist is not built, so http://localhost:8000 shows no app", fix)
    built = index.stat().st_mtime
    newer = [p for p in src_dir.rglob("*") if p.is_file() and p.stat().st_mtime > built] if src_dir.is_dir() else []
    if newer:
        return Check("web app build", WARN, f"web/src changed after the last build ({newer[0].name} and {len(newer) - 1} more)", fix)
    return Check("web app build", PASS, str(dist_dir))


# --- the machine -----------------------------------------------------------------


def check_port(port: int, host: str = "127.0.0.1", timeout: float = 1.0) -> Check:
    """Nothing is already listening on the port the server will use."""
    name = f"port {port}"
    try:
        with socket.create_connection((host, port), timeout=timeout):
            listening = True
    except OSError:
        listening = False
    if not listening:
        return Check(name, PASS, "free")
    who = "something"
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=2) as reply:
            if json.loads(reply.read()).get("chunks") is not None:
                who = "a ZoneWise server (an earlier run?)"
    except Exception:  # not ZoneWise, or not HTTP: "something" is the honest answer
        pass
    return Check(
        name,
        FAIL,
        f"already in use by {who}",
        f"Get-NetTCPConnection -LocalPort {port}  then  Stop-Process -Id <OwningProcess>   (or start on another port: --port {port + 1})",
    )


def check_disk(label: str, path: Path, usage: Callable[[Path], Any] = shutil.disk_usage) -> Check:
    """Free space on a drive the app, its logs, the caches or the page file use."""
    try:
        free_mb = int(usage(path).free / MEGABYTE)
    except OSError as error:
        return Check(f"disk space {label}", WARN, f"could not be read ({error})")
    name = f"disk space {label}"
    detail = f"{free_mb / 1024:.1f} GB free on {path.drive or path}"
    fix = "free some space on that drive (empty the Recycle Bin, uninstall something, or move large downloads)"
    if free_mb < DISK_FAIL_MB:
        return Check(name, FAIL, detail + " - installs, logs and the page file will start failing", fix)
    if free_mb < DISK_WARN_MB:
        return Check(name, WARN, detail + " - tight", fix)
    return Check(name, PASS, detail)


def available_memory_mb() -> tuple[int | None, int | None]:
    """(physical memory available, memory the system can still commit) in MB, or Nones.

    On Windows the second figure is what a program can still allocate before the OS
    refuses, which is the one that fails first when the system drive (and so the page
    file) is full. Linux reports MemAvailable for both. Elsewhere it is unknown.
    """
    if sys.platform == "win32":

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_ulong),
                ("load", ctypes.c_ulong),
                ("total_phys", ctypes.c_ulonglong),
                ("avail_phys", ctypes.c_ulonglong),
                ("total_commit", ctypes.c_ulonglong),
                ("avail_commit", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("avail_virtual", ctypes.c_ulonglong),
                ("avail_extended", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return int(status.avail_phys / MEGABYTE), int(status.avail_commit / MEGABYTE)
        return None, None
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text().splitlines():
            if line.startswith("MemAvailable:"):
                kb = int(line.split()[1])
                return kb // 1024, kb // 1024
    return None, None


def check_memory(physical_mb: int | None, commit_mb: int | None) -> Check:
    """Enough free memory to load the embedding model and the indexes."""
    known = [v for v in (physical_mb, commit_mb) if v is not None]
    if not known:
        return Check("free memory", SKIP, "not measurable on this system")
    low = min(known)
    detail = f"{physical_mb} MB physical and {commit_mb} MB commit available; the lower is {low} MB"
    fix = "close browsers and other heavy programs (and free space on C:, which holds the page file), then re-run"
    if low < MEMORY_FAIL_MB:
        return Check("free memory", FAIL, detail + " - the embedding model failed to load below this", fix)
    if low < MEMORY_WARN_MB:
        return Check("free memory", WARN, detail + " - tight", fix)
    return Check("free memory", PASS, detail)


def index_counts() -> dict[str, int]:
    """How many chunks the chunk file, the keyword index and the vector index each hold.

    Imports are inside the function because chromadb is slow to import and a preflight
    that fails early on a missing file should not pay for it.
    """
    import chromadb

    from app.config import settings
    from app.indexing import load_bm25, read_chunks

    _, bm25_ids = load_bm25(settings.bm25_path)
    collection = chromadb.PersistentClient(path=str(settings.chroma_dir)).get_collection(settings.collection_name)
    return {
        "chunks": len(read_chunks(settings.processed_dir / "chunks.jsonl")),
        "keyword": len(bm25_ids),
        "vector": collection.count(),
    }


# --- the one network call --------------------------------------------------------


def ask_llm() -> tuple[str, int, int]:
    """Send the same tiny ping `python -m app.llm` sends: (reply text, tokens in, out)."""
    from app.llm import PING_PROMPT, get_llm, text_of, usage_of

    reply = get_llm().chat(messages=[{"role": "user", "content": PING_PROMPT}], max_tokens=64)
    sent, received = usage_of(reply)
    return text_of(reply), sent, received



def status_of(error: Exception) -> int | None:
    """The HTTP status carried by an SDK error, found without importing the SDK."""
    status = getattr(error, "status_code", None)
    return status if isinstance(status, int) else None


def scrub(text: str, secrets: Iterable[str | None]) -> str:
    """`text` with every secret replaced, so an error message can never leak a key."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[key]")
    return text


def check_llm_ping(ask: Callable[[], Any], secrets: Iterable[str | None] = ()) -> Check:
    """One tiny real request. `ask` returns (reply text, tokens in, tokens out)."""
    name = "LLM ping"
    started = time.monotonic()
    try:
        text, sent, received = ask()
    except Exception as error:
        status = status_of(error)
        message = scrub(f"{type(error).__name__}: {error}", secrets)[:200]
        if status == 429:
            return Check(
                name,
                WARN,
                "rate limited, but the key works. Free-tier limits reset; answers will be slow or refused until then",
                "wait a minute and re-run, and do not spend tokens before the demo. Search-only mode still works",
            )
        if status in (401, 403):
            return Check(name, FAIL, f"the key was rejected ({message})", "create a new key at https://console.groq.com/keys and put it in .env")
        return Check(name, FAIL, message, "check the internet connection, then: uv run python -m app.llm")
    seconds = time.monotonic() - started
    return Check(name, PASS, f"replied {text.strip()[:40]!r} in {seconds:.1f} s ({sent} tokens in, {received} out)")


# --- the report ------------------------------------------------------------------


def exit_code(checks: Iterable[Check]) -> int:
    """1 when any check failed, else 0. A warning does not fail the preflight."""
    return 1 if any(check.status == FAIL for check in checks) else 0


def format_report(checks: list[Check]) -> str:
    """One line per check, the fix underneath each failure or warning, and a total."""
    lines = ["ZoneWise preflight", "-" * 18]
    for check in checks:
        lines.append(f"{check.status:<5} {check.name:<30} {check.detail}")
        if check.fix and check.status in (FAIL, WARN):
            lines.append(f"      fix: {check.fix}")
    counts = {status: sum(c.status == status for c in checks) for status in (PASS, WARN, FAIL, SKIP)}
    lines.append("")
    lines.append(
        f"{counts[PASS]} passed, {counts[WARN]} warning(s), {counts[FAIL]} failed, {counts[SKIP]} skipped."
    )
    lines.append(
        "READY for the demo." if exit_code(checks) == 0 else "NOT READY: fix the FAIL lines above, then run this again."
    )
    return "\n".join(lines)


def system_temp_dir() -> Path:
    """The folder installs and test runs write temporary files to."""
    return Path(tempfile.gettempdir())
