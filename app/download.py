"""Download the source PDFs that data/sources.csv lists, for a fresh clone.

`scripts/download_sources.py` is the thin command-line wrapper; the logic lives here so it
can be tested with a fake HTTP function and a temporary folder, and no test ever touches
the network.

Two kinds of row are wanted. `include=yes` rows are the documents the index is built from
and go in `data/raw/`. `include=reference` rows (the land-use plan, used by hand and never
indexed) go in `data/reference/`, because `scripts/01_check_sources.py` treats a missing one
as a problem and `rebuild_all.ps1` stops there. A row whose URL ends in `.pdf` is fetched
directly. A row whose URL is a web page (the
High Court order is on indiankanoon.org) cannot be fetched this way, so the caller prints
manual steps for it instead of guessing.

A download is written to a `.part` file first and renamed only after its first four bytes
read `%PDF`, so an HTML error page saved under a `.pdf` name can never end up in
`data/raw/`, and an interrupted download never leaves a half file that looks finished.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests

#: Sent with every request, the same identifying string the other network scripts use.
USER_AGENT = "ZoneWise/0.1 (student project)"
#: Seconds to wait for the server before giving up on one file.
TIMEOUT_S = 60
#: The first bytes of every real PDF.
PDF_MAGIC = b"%PDF"
#: Bytes read from the network at a time.
BLOCK_BYTES = 64 * 1024

#: The `include` values this module fetches. `no` rows are documents we decided against.
WANTED_INCLUDES = ("yes", "reference")

#: What `plan_downloads` decides for one document.
PRESENT = "present"
DOWNLOAD = "download"
MANUAL = "manual"


class DownloadError(RuntimeError):
    """A download failed; the message says why, in a sentence a person can act on."""


@dataclass(frozen=True)
class Plan:
    """What to do about one wanted document."""

    doc_id: str
    title: str
    url: str
    dest: Path
    action: str
    include: str = "yes"


def is_direct_pdf_url(url: str) -> bool:
    """True when the URL's path ends in .pdf, ignoring any query string or capitals."""
    return urlparse(url).path.lower().endswith(".pdf")


def plan_downloads(
    rows: Iterable[dict[str, str]],
    out_dir: Path,
    only: Iterable[str] | None = None,
    reference_dir: Path | None = None,
) -> list[Plan]:
    """One Plan per wanted row (or per row named in `only`), in CSV order.

    `include=yes` rows go in `out_dir`; `include=reference` rows go in `reference_dir`,
    which defaults to `out_dir` so a single `--out-dir` collects everything.
    """
    wanted = set(only) if only else None
    plans: list[Plan] = []
    for row in rows:
        doc_id = (row.get("doc_id") or "").strip()
        include = (row.get("include") or "").strip().lower()
        if not doc_id or include not in WANTED_INCLUDES:
            continue
        if wanted is not None and doc_id not in wanted:
            continue
        folder = (reference_dir or out_dir) if include == "reference" else out_dir
        dest = folder / f"{doc_id}.pdf"
        url = (row.get("url") or "").strip()
        if dest.is_file() and dest.stat().st_size > 0:
            action = PRESENT
        elif is_direct_pdf_url(url):
            action = DOWNLOAD
        else:
            action = MANUAL
        plans.append(Plan(doc_id, (row.get("title") or "").strip(), url, dest, action, include))
    return plans


def unknown_ids(rows: Iterable[dict[str, str]], only: Iterable[str]) -> list[str]:
    """Names in `only` that are not a wanted (include=yes or reference) doc_id in the CSV."""
    known = {
        (row.get("doc_id") or "").strip()
        for row in rows
        if (row.get("include") or "").strip().lower() in WANTED_INCLUDES
    }
    return sorted(set(only) - known)


def fetch_pdf(
    url: str,
    dest: Path,
    get: Callable[..., requests.Response] = requests.get,
    timeout: float = TIMEOUT_S,
) -> int:
    """Download one PDF to `dest` and return its size in bytes.

    Raises DownloadError for a network failure, an HTTP error status, or a body that does
    not start with %PDF. In every failure case nothing is left at `dest`.
    """
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    head = b""
    try:
        with get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout, stream=True) as response:
            response.raise_for_status()
            with part.open("wb") as handle:
                for block in response.iter_content(chunk_size=BLOCK_BYTES):
                    if not block:
                        continue
                    if len(head) < len(PDF_MAGIC):
                        head = (head + block)[: len(PDF_MAGIC)]
                        if len(head) == len(PDF_MAGIC) and head != PDF_MAGIC:
                            raise DownloadError(
                                "the server sent something that is not a PDF (an error or "
                                "login page, most likely)"
                            )
                    handle.write(block)
                    size += len(block)
        if head != PDF_MAGIC:
            raise DownloadError("the server sent an empty or truncated file")
        part.replace(dest)
    except requests.exceptions.SSLError as error:
        raise DownloadError(
            "Python could not verify the server's TLS certificate, so nothing was "
            "downloaded. Browsers often cope with certificates that Python rejects, so "
            f"download the file in a browser instead ({type(error).__name__})"
        ) from error
    except requests.RequestException as error:
        raise DownloadError(f"{type(error).__name__}: {error}") from error
    finally:
        part.unlink(missing_ok=True)
    return size


def manual_steps(plan: Plan) -> list[str]:
    """Numbered steps for a document that cannot be fetched automatically."""
    return [
        f"1. Open {plan.url} in a browser.",
        "2. Save the document as a PDF: use the page's own 'download as PDF' link if it has",
        "   one, otherwise the browser's Print, then 'Save as PDF'.",
        f"3. Save it as {plan.dest}",
        "4. Check it with: uv run python scripts/01_check_sources.py",
        "   (A PDF made a different way can paginate differently from the one this project",
        "   was built on, so page numbers cited from this document may differ.)",
    ]
