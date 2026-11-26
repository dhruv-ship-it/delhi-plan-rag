"""app/preflight.py: each check, with temporary folders and fakes.

Nothing here touches the real data, the network or an API key.
"""

import json
import os
import socket
from types import SimpleNamespace

import pytest

from app.preflight import (
    FAIL,
    PASS,
    SKIP,
    WARN,
    Check,
    available_memory_mb,
    check_data,
    check_disk,
    check_env_file,
    check_gazetteer,
    check_layers,
    check_llm_key,
    check_llm_ping,
    check_memory,
    check_port,
    check_web_dist,
    exit_code,
    format_report,
    scrub,
)

SECRET = "gsk_" + "x" * 48


# --- .env and the key --------------------------------------------------------------


def test_env_file_present_and_missing(tmp_path) -> None:
    missing = check_env_file(tmp_path)
    assert missing.status == FAIL and "Copy-Item .env.example .env" in missing.fix
    (tmp_path / ".env").write_text("X=1", encoding="utf-8")
    assert check_env_file(tmp_path).status == PASS


def test_llm_key_states() -> None:
    ok = check_llm_key("groq", "openai/gpt-oss-120b", usable=True, forced_fake=False)
    assert ok.status == PASS and "groq/openai/gpt-oss-120b" in ok.detail
    bad = check_llm_key("groq", "m", usable=False, forced_fake=False)
    assert bad.status == FAIL and "GROQ_API_KEY=gsk_" in bad.fix
    assert "ANTHROPIC_API_KEY" in check_llm_key("anthropic", "m", usable=False, forced_fake=False).fix
    assert check_llm_key("groq", "m", usable=True, forced_fake=True).status == WARN


# --- the data ----------------------------------------------------------------------


def make_data(root) -> None:
    (root / "processed").mkdir(parents=True)
    (root / "processed" / "chunks.jsonl").write_text("{}\n", encoding="utf-8")
    (root / "index" / "chroma").mkdir(parents=True)
    (root / "index" / "bm25.pkl").write_bytes(b"x")
    (root / "index" / "chroma" / "chroma.sqlite3").write_bytes(b"x")
    (root / "layers" / "dda").mkdir(parents=True)
    (root / "layers" / "dda" / "a.geojson").write_text("{}", encoding="utf-8")


def test_data_missing_names_what_is_missing_and_gives_the_rebuild_command(tmp_path) -> None:
    result = check_data(tmp_path / "empty", lambda: {"chunks": 1})
    assert result.status == FAIL
    assert "the keyword index" in result.detail and "rebuild_all.ps1" in result.fix


def test_data_passes_when_the_three_counts_agree(tmp_path) -> None:
    make_data(tmp_path)
    result = check_data(tmp_path, lambda: {"chunks": 653, "keyword": 653, "vector": 653})
    assert result.status == PASS and "653 chunks" in result.detail


def test_data_fails_when_the_counts_disagree_or_one_is_empty(tmp_path) -> None:
    make_data(tmp_path)
    disagree = check_data(tmp_path, lambda: {"chunks": 653, "keyword": 700, "vector": 653})
    assert disagree.status == FAIL and "keyword 700" in disagree.detail
    empty = check_data(tmp_path, lambda: {"chunks": 0, "keyword": 0, "vector": 0})
    assert empty.status == FAIL


def test_data_fails_cleanly_when_an_index_cannot_be_read(tmp_path) -> None:
    make_data(tmp_path)

    def broken() -> dict[str, int]:
        raise ValueError("bad pickle")

    result = check_data(tmp_path, broken)
    assert result.status == FAIL and "ValueError" in result.detail


def test_layers(tmp_path) -> None:
    (tmp_path / "a.geojson").write_text("{}", encoding="utf-8")
    (tmp_path / "b.geojson").write_text("", encoding="utf-8")  # an empty download
    result = check_layers(tmp_path, ["a", "b", "c"])
    assert result.status == FAIL and "b, c" in result.detail and "06_fetch_layers.py" in result.fix
    assert check_layers(tmp_path, ["a"]).status == PASS


def test_gazetteer_is_optional_and_counts_stations(tmp_path) -> None:
    path = tmp_path / "metro_stations.json"
    assert check_gazetteer(path).status == WARN
    path.write_text(json.dumps({"_source": "osm", "stations": [{"name": "a"}, {"name": "b"}]}), encoding="utf-8")
    ok = check_gazetteer(path)
    assert ok.status == PASS and "2 stations" in ok.detail
    path.write_text(json.dumps({"stations": []}), encoding="utf-8")
    assert check_gazetteer(path).status == WARN
    path.write_text("not json", encoding="utf-8")
    assert check_gazetteer(path).status == WARN


def test_web_dist_missing_built_and_stale(tmp_path) -> None:
    dist, src = tmp_path / "dist", tmp_path / "src"
    src.mkdir()
    (src / "App.jsx").write_text("x", encoding="utf-8")
    missing = check_web_dist(dist, src)
    assert missing.status == FAIL and "npm run build" in missing.fix

    dist.mkdir()
    index = dist / "index.html"
    index.write_text("<html>", encoding="utf-8")
    os.utime(index, (1_000_000_100, 1_000_000_100))
    os.utime(src / "App.jsx", (1_000_000_000, 1_000_000_000))
    assert check_web_dist(dist, src).status == PASS

    os.utime(src / "App.jsx", (1_000_000_200, 1_000_000_200))
    assert check_web_dist(dist, src).status == WARN


# --- the machine -------------------------------------------------------------------


def test_port_free_and_in_use() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    assert check_port(port).status == PASS  # closed again, so free

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        busy = check_port(listener.getsockname()[1])
    assert busy.status == FAIL and "already in use" in busy.detail and "--port" in busy.fix


@pytest.mark.parametrize(
    "free_mb, status",
    [(50, FAIL), (199, FAIL), (500, WARN), (2047, WARN), (2048, PASS), (100_000, PASS)],
)
def test_disk_thresholds(tmp_path, free_mb: int, status: str) -> None:
    fake = lambda _path: SimpleNamespace(free=free_mb * 1024 * 1024)  # noqa: E731
    assert check_disk("(test)", tmp_path, usage=fake).status == status


def test_disk_that_cannot_be_read_is_a_warning_not_a_crash(tmp_path) -> None:
    def boom(_path):
        raise OSError("no such drive")

    assert check_disk("(test)", tmp_path, usage=boom).status == WARN


@pytest.mark.parametrize(
    "physical, commit, status",
    [(500, 4000, FAIL), (4000, 900, FAIL), (1500, 1720, WARN), (8000, 9000, PASS)],
)
def test_memory_uses_the_lower_of_the_two_figures(physical: int, commit: int, status: str) -> None:
    assert check_memory(physical, commit).status == status


def test_memory_unknown_is_skipped() -> None:
    assert check_memory(None, None).status == SKIP


def test_available_memory_returns_a_pair_of_numbers_or_nones() -> None:
    physical, commit = available_memory_mb()
    assert physical is None or physical > 0
    assert commit is None or commit > 0


# --- the ping ----------------------------------------------------------------------


class StatusError(Exception):
    def __init__(self, status: int, message: str = "") -> None:
        super().__init__(message)
        self.status_code = status


def test_ping_success_reports_tokens() -> None:
    result = check_llm_ping(lambda: ("ZoneWise online", 17, 4))
    assert result.status == PASS and "17 tokens in" in result.detail


def test_ping_rate_limit_is_a_warning_because_the_key_works() -> None:
    def ask():
        raise StatusError(429, "too many requests")

    result = check_llm_ping(ask)
    assert result.status == WARN and "key works" in result.detail


def test_ping_rejected_key_fails_and_points_at_the_key_page() -> None:
    def ask():
        raise StatusError(401, "invalid api key")

    result = check_llm_ping(ask)
    assert result.status == FAIL and "console.groq.com/keys" in result.fix


def test_ping_other_failure_fails() -> None:
    def ask():
        raise ConnectionError("no route to host")

    result = check_llm_ping(ask)
    assert result.status == FAIL and "ConnectionError" in result.detail


def test_an_error_message_can_never_leak_the_key() -> None:
    def ask():
        raise StatusError(400, f"bad request for key {SECRET}")

    result = check_llm_ping(ask, secrets=[SECRET])
    assert SECRET not in result.detail and "[key]" in result.detail
    assert scrub(f"a {SECRET} b", [SECRET, None, ""]) == "a [key] b"


# --- the report --------------------------------------------------------------------


def test_report_shows_a_fix_under_each_failure_and_the_verdict() -> None:
    checks = [
        Check("a", PASS, "fine"),
        Check("b", WARN, "tight", "do this"),
        Check("c", FAIL, "broken", "run that"),
        Check("d", SKIP, "not run", "ignored for a skip"),
    ]
    report = format_report(checks)
    assert "fix: do this" in report and "fix: run that" in report
    assert "ignored for a skip" not in report
    assert "1 passed, 1 warning(s), 1 failed, 1 skipped." in report
    assert "NOT READY" in report and exit_code(checks) == 1


def test_warnings_and_skips_alone_are_ready() -> None:
    checks = [Check("a", PASS, "fine"), Check("b", WARN, "tight", "x"), Check("c", SKIP, "no")]
    assert exit_code(checks) == 0 and "READY for the demo." in format_report(checks)
