"""Check that ZoneWise is ready to demo: files, key, index, layers, port, disk, memory.

    uv run python scripts/preflight.py             everything, including one tiny LLM ping
    uv run python scripts/preflight.py --no-llm    everything except the ping (no network)

Prints PASS, FAIL, WARN or SKIP for each check and, under every failure, the exact command
that fixes it. Exits 1 if anything FAILED, so it can gate a launch script. Changes nothing
and never prints the API key. The one network call is a ping of about a dozen tokens, so
running it before a demo does not spend the free tier's daily allowance. The checks are in
app/preflight.py.
"""

import argparse
import sys
from pathlib import Path

from app.config import DATA_DIR, env_int, settings
from app.extract import use_utf8_output
from app.preflight import (
    SKIP,
    Check,
    ask_llm,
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
    index_counts,
    system_temp_dir,
)
from app.spatial import CORE_LAYERS


def ping_check(skip: bool, usable: bool, forced_fake: bool) -> Check:
    """The LLM ping, or a SKIP that says why it was not sent."""
    if skip:
        return Check("LLM ping", SKIP, "skipped with --no-llm")
    if forced_fake:
        return Check("LLM ping", SKIP, "the scripted stand-in is forced, so there is nothing to ping")
    if not usable:
        return Check("LLM ping", SKIP, "no usable key, so nothing was sent")
    return check_llm_ping(ask_llm, secrets=[settings.groq_api_key, settings.anthropic_api_key])


def main(argv: list[str] | None = None) -> int:
    """Run every check, print the report, return the exit code."""
    use_utf8_output()
    parser = argparse.ArgumentParser(description="Check that ZoneWise is ready to demo.")
    parser.add_argument("--no-llm", action="store_true", help="skip the one tiny LLM request")
    parser.add_argument("--port", type=int, default=env_int("PORT", 8000), help="port the server will use")
    args = parser.parse_args(argv)

    root = settings.project_root
    checks = [
        check_env_file(root),
        check_llm_key(settings.llm_provider, settings.llm_model, settings.llm_available, settings.use_fake_llm),
        check_data(DATA_DIR, index_counts),
        check_layers(settings.dda_layers_dir, CORE_LAYERS),
        check_gazetteer(settings.gazetteer_path),
        check_web_dist(settings.web_dist_dir, root / "web" / "src"),
        check_port(args.port),
        check_disk("(project drive)", root),
    ]
    temp = Path(system_temp_dir())
    if temp.drive.lower() != root.drive.lower():
        checks.append(check_disk("(temp drive)", temp))
    checks.append(check_memory(*available_memory_mb()))
    checks.append(ping_check(args.no_llm, settings.llm_available, settings.use_fake_llm))

    print(format_report(checks))
    return exit_code(checks)


if __name__ == "__main__":
    sys.exit(main())
