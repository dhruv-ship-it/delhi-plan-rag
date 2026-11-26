"""app/download.py: choosing what to fetch, and fetching a PDF safely.

Nothing here touches the network: `fetch_pdf` takes the HTTP function as a parameter and
these tests hand it a scripted stand-in.
"""

import pytest
import requests

from app.download import (
    DOWNLOAD,
    MANUAL,
    PRESENT,
    DownloadError,
    Plan,
    fetch_pdf,
    is_direct_pdf_url,
    manual_steps,
    plan_downloads,
    unknown_ids,
)

ROWS = [
    {"doc_id": "DOC_PDF", "title": "A direct PDF", "include": "yes", "url": "https://x.example/a/file.pdf"},
    {"doc_id": "DOC_PAGE", "title": "A web page", "include": "yes", "url": "https://k.example/doc/123/"},
    {"doc_id": "DOC_SKIPPED", "title": "Not wanted", "include": "no", "url": "https://x.example/b.pdf"},
    {"doc_id": "DOC_REF", "title": "By hand", "include": "reference", "url": "https://x.example/c.pdf"},
]


class FakeResponse:
    """A stand-in for requests.Response that streams the bytes it was given."""

    def __init__(self, body: bytes, status: int = 200, blocks: int = 1) -> None:
        self.body = body
        self.status = status
        self.blocks = blocks

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc) -> None:
        return None

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise requests.HTTPError(f"{self.status} error")

    def iter_content(self, chunk_size: int):
        size = max(1, len(self.body) // self.blocks)
        for start in range(0, len(self.body), size):
            yield self.body[start : start + size]


def fake_get(response: FakeResponse):
    """An HTTP function that always returns `response` and remembers how it was called."""
    calls: list[dict] = []

    def get(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return response

    get.calls = calls
    return get


# --- is_direct_pdf_url ------------------------------------------------------------


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://dda.gov.in/sites/default/files/notice/faqs_on_mpd-2047.pdf", True),
        ("https://x.example/file.PDF", True),
        ("https://x.example/file.pdf?download=1", True),
        ("https://indiankanoon.org/doc/28108780/", False),
        ("https://x.example/viewer?file=a.pdf", False),
        ("", False),
    ],
)
def test_is_direct_pdf_url(url: str, expected: bool) -> None:
    assert is_direct_pdf_url(url) is expected


# --- plan_downloads ---------------------------------------------------------------


def test_plan_covers_yes_and_reference_rows_in_csv_order_and_skips_no(tmp_path) -> None:
    plans = plan_downloads(ROWS, tmp_path)
    assert [(p.doc_id, p.action) for p in plans] == [
        ("DOC_PDF", DOWNLOAD),
        ("DOC_PAGE", MANUAL),
        ("DOC_REF", DOWNLOAD),
    ]
    assert plans[0].dest == tmp_path / "DOC_PDF.pdf"
    assert [p.include for p in plans] == ["yes", "yes", "reference"]


def test_a_reference_row_goes_in_the_reference_folder(tmp_path) -> None:
    raw_dir, reference_dir = tmp_path / "raw", tmp_path / "reference"
    dests = {p.doc_id: p.dest for p in plan_downloads(ROWS, raw_dir, reference_dir=reference_dir)}
    assert dests["DOC_PDF"] == raw_dir / "DOC_PDF.pdf"
    assert dests["DOC_REF"] == reference_dir / "DOC_REF.pdf"


def test_existing_file_is_skipped_but_an_empty_one_is_not(tmp_path) -> None:
    (tmp_path / "DOC_PDF.pdf").write_bytes(b"%PDF-1.7 something")
    (tmp_path / "DOC_PAGE.pdf").write_bytes(b"")
    actions = {p.doc_id: p.action for p in plan_downloads(ROWS, tmp_path)}
    assert actions == {"DOC_PDF": PRESENT, "DOC_PAGE": MANUAL, "DOC_REF": DOWNLOAD}


def test_only_narrows_the_plan(tmp_path) -> None:
    plans = plan_downloads(ROWS, tmp_path, only=["DOC_PAGE"])
    assert [p.doc_id for p in plans] == ["DOC_PAGE"]


def test_unknown_ids_reports_names_that_are_not_wanted_documents() -> None:
    assert unknown_ids(ROWS, ["DOC_PDF", "DOC_REF", "DOC_SKIPPED", "NOPE"]) == ["DOC_SKIPPED", "NOPE"]


# --- fetch_pdf --------------------------------------------------------------------


def test_fetch_writes_a_pdf_and_leaves_no_part_file(tmp_path) -> None:
    dest = tmp_path / "out" / "A.pdf"
    body = b"%PDF-1.7\n" + b"x" * 1000
    get = fake_get(FakeResponse(body, blocks=5))
    size = fetch_pdf("https://x.example/a.pdf", dest, get=get, timeout=7)
    assert size == len(body)
    assert dest.read_bytes() == body
    assert not (tmp_path / "out" / "A.pdf.part").exists()
    call = get.calls[0]
    assert call["timeout"] == 7 and call["stream"] is True
    assert "ZoneWise" in call["headers"]["User-Agent"]


def test_fetch_rejects_an_html_page_and_leaves_nothing(tmp_path) -> None:
    dest = tmp_path / "A.pdf"
    get = fake_get(FakeResponse(b"<html><body>Access denied</body></html>"))
    with pytest.raises(DownloadError, match="not a PDF"):
        fetch_pdf("https://x.example/a.pdf", dest, get=get)
    assert list(tmp_path.iterdir()) == []


def test_fetch_checks_the_magic_even_when_the_first_block_is_tiny(tmp_path) -> None:
    dest = tmp_path / "A.pdf"
    get = fake_get(FakeResponse(b"%PDF-1.4 body", blocks=13))  # one byte at a time
    assert fetch_pdf("https://x.example/a.pdf", dest, get=get) == len(b"%PDF-1.4 body")
    assert dest.exists()


def test_fetch_rejects_an_empty_body(tmp_path) -> None:
    with pytest.raises(DownloadError, match="empty or truncated"):
        fetch_pdf("https://x.example/a.pdf", tmp_path / "A.pdf", get=fake_get(FakeResponse(b"")))
    assert list(tmp_path.iterdir()) == []


def test_fetch_turns_an_http_error_into_a_download_error(tmp_path) -> None:
    get = fake_get(FakeResponse(b"nope", status=404))
    with pytest.raises(DownloadError, match="HTTPError"):
        fetch_pdf("https://x.example/a.pdf", tmp_path / "A.pdf", get=get)
    assert list(tmp_path.iterdir()) == []


def test_fetch_turns_a_network_failure_into_a_download_error(tmp_path) -> None:
    def get(url, **kwargs):
        raise requests.ConnectTimeout("timed out")

    with pytest.raises(DownloadError, match="ConnectTimeout"):
        fetch_pdf("https://x.example/a.pdf", tmp_path / "A.pdf", get=get)
    assert list(tmp_path.iterdir()) == []


def test_a_certificate_failure_says_so_and_does_not_hide_behind_a_stack_trace(tmp_path) -> None:
    def get(url, **kwargs):
        raise requests.exceptions.SSLError("unable to get local issuer certificate")

    with pytest.raises(DownloadError, match="TLS certificate") as caught:
        fetch_pdf("https://x.example/a.pdf", tmp_path / "A.pdf", get=get)
    assert "browser" in str(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_a_failed_refetch_does_not_destroy_an_existing_file(tmp_path) -> None:
    dest = tmp_path / "A.pdf"
    dest.write_bytes(b"%PDF-1.7 the good copy")
    with pytest.raises(DownloadError):
        fetch_pdf("https://x.example/a.pdf", dest, get=fake_get(FakeResponse(b"<html>")))
    assert dest.read_bytes() == b"%PDF-1.7 the good copy"


# --- manual_steps -----------------------------------------------------------------


def test_manual_steps_name_the_url_and_the_exact_destination(tmp_path) -> None:
    plan = Plan("DOC_PAGE", "A web page", "https://k.example/doc/123/", tmp_path / "DOC_PAGE.pdf", MANUAL)
    text = "\n".join(manual_steps(plan))
    assert "https://k.example/doc/123/" in text
    assert str(tmp_path / "DOC_PAGE.pdf") in text
    assert "01_check_sources.py" in text
