"""Download the source PDFs that data/sources.csv lists, into data/raw/<doc_id>.pdf.

    uv run python scripts/download_sources.py --dry-run     show the plan, touch nothing
    uv run python scripts/download_sources.py               download what is missing
    uv run python scripts/download_sources.py --only MPD47_FAQ --out-dir some_folder

Rows with include=yes go in data/raw/; the one include=reference row (the land-use plan,
used by hand, never indexed) goes in data/reference/, because 01_check_sources.py expects
it there. A file that already exists is skipped, so the script is safe to re-run. A document whose URL is a PDF is downloaded (60 second timeout,
and the file must start with %PDF or it is thrown away); a document whose URL is a web page
cannot be, so the exact manual steps are printed instead. Needs the network, except with
--dry-run. The logic is in app/download.py.
"""

import argparse
import sys
import time
from pathlib import Path

from app.config import settings
from app.download import (
    DOWNLOAD,
    MANUAL,
    PRESENT,
    TIMEOUT_S,
    DownloadError,
    fetch_pdf,
    manual_steps,
    plan_downloads,
    unknown_ids,
)
from app.extract import read_sources, use_utf8_output

#: Seconds between two downloads, so a second file never follows the first instantly.
PAUSE_S = 1.0
MEGABYTE = 1024 * 1024


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """The command line."""
    parser = argparse.ArgumentParser(description="Download the ZoneWise source PDFs.")
    parser.add_argument("--dry-run", action="store_true", help="print the plan; download nothing")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="put every file in this folder (default: data/raw, and data/reference for the reference row)",
    )
    parser.add_argument(
        "--only", action="append", default=[], metavar="DOC_ID", help="fetch just this doc_id (repeatable)"
    )
    parser.add_argument("--timeout", type=float, default=TIMEOUT_S, help="seconds per file (default 60)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Plan, then (unless --dry-run) download; print a summary; exit 1 if anything is missing."""
    use_utf8_output()
    args = parse_args(argv)
    print("ZoneWise source download" + (" (dry run)" if args.dry_run else ""))
    print("-" * 24)

    if not settings.sources_csv.exists():
        print("data/sources.csv is missing, so there is nothing to download.")
        return 1
    rows = read_sources(settings.sources_csv)
    unknown = unknown_ids(rows, args.only)
    if unknown:
        print(f"Not an include=yes doc_id in data/sources.csv: {', '.join(unknown)}")
        return 1

    raw_dir = args.out_dir or settings.raw_dir
    reference_dir = args.out_dir or settings.reference_dir
    plans = plan_downloads(rows, raw_dir, args.only, reference_dir)
    if not plans:
        print("No include=yes or include=reference documents found in data/sources.csv.")
        return 1

    downloaded: list[str] = []
    failed: list[str] = []
    for plan in plans:
        label = f"{plan.doc_id:<28}"
        pad = " " * 28
        if plan.action == PRESENT:
            print(f"{label} already present ({plan.dest.stat().st_size / MEGABYTE:.1f} MB), skipped")
        elif plan.action == DOWNLOAD and args.dry_run:
            print(f"{label} would download {plan.url}")
            print(f"{pad} -> {plan.dest}")
        elif plan.action == DOWNLOAD:
            print(f"{label} downloading {plan.url}")
            try:
                size = fetch_pdf(plan.url, plan.dest, timeout=args.timeout)
            except DownloadError as error:
                failed.append(plan.doc_id)
                print(f"{pad} FAILED: {error}")
                print(f"{pad} Fallback: open the URL in a browser and save the file as")
                print(f"{pad} {plan.dest}")
            else:
                downloaded.append(plan.doc_id)
                print(f"{pad} saved {size / MEGABYTE:.1f} MB -> {plan.dest}")
            time.sleep(PAUSE_S)
        else:
            print(f"{label} cannot be downloaded automatically: {plan.title or plan.url}")
            for line in manual_steps(plan):
                print(f"{pad} {line}")

    manual = [p.doc_id for p in plans if p.action == MANUAL]
    present = [p.doc_id for p in plans if p.action == PRESENT]
    print()
    print("Summary")
    print(f"  already present: {len(present)}")
    if args.dry_run:
        print(f"  would download:  {sum(p.action == DOWNLOAD for p in plans)}")
    else:
        print(f"  downloaded:      {len(downloaded)}")
        print(f"  failed:          {len(failed)}")
    print(f"  manual step:     {len(manual)}" + (f" ({', '.join(manual)})" if manual else ""))
    print(f"  folders:         {raw_dir}" + (f" and {reference_dir}" if reference_dir != raw_dir else ""))
    if args.dry_run:
        return 0
    if failed or manual:
        print("Some documents are still missing; follow the steps above, then re-run this script.")
        return 1
    print("Next: uv run python scripts/01_check_sources.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
