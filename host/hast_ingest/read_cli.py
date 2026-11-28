"""hast-read: list and read stored readings by site, date and node (FR-018, UC-003).

Uses the standard AWS credential chain; run it with the read-only reader credentials,
e.g. AWS_PROFILE=hast-reader. Example:

    hast-read --bucket my-bucket --site lab --from 2026-11-26 --to 2026-11-27 --node 3
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Iterable
from datetime import date
from typing import TextIO

from .reader import find_readings
from .record import FIELDS, Record
from .store import StoreError


def write_records(records: Iterable[Record], fmt: str, out: TextIO) -> int:
    """Write records as CSV (with header) or JSON Lines; return how many were written."""
    count = 0
    if fmt == "csv":
        writer = csv.DictWriter(out, fieldnames=FIELDS)
        writer.writeheader()
        for record in records:
            writer.writerow(record.to_dict())
            count += 1
    else:
        for record in records:
            out.write(record.to_json() + "\n")
            count += 1
    return count


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bucket", required=True, help="bucket holding the readings")
    parser.add_argument("--site", required=True, help="site identifier")
    parser.add_argument(
        "--from",
        dest="first",
        required=True,
        type=date.fromisoformat,
        help="first UTC date, YYYY-MM-DD",
    )
    parser.add_argument(
        "--to",
        dest="last",
        type=date.fromisoformat,
        help="last UTC date, YYYY-MM-DD (default: same as --from)",
    )
    parser.add_argument("--node", type=int, help="only this leaf node (1-15)")
    parser.add_argument("--format", choices=("csv", "jsonl"), default="csv")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Entry point for the hast-read command; returns the exit status (1 on a store error)."""
    args = parse_args(argv)
    from .s3_store import S3Store  # provider adapter, loaded only when actually reading

    try:
        records = find_readings(
            S3Store(args.bucket), args.site, args.first, args.last or args.first, args.node
        )
        count = write_records(records, args.format, sys.stdout)
    except StoreError as err:
        print(f"hast-read: can't read s3://{args.bucket}: {err}", file=sys.stderr)
        return 1
    print(f"{count} readings", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
