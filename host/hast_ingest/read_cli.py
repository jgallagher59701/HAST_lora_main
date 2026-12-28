"""hast-read: download stored readings as CSV, by site, date and node (FR-018, UC-003).

Uses the standard AWS credential chain; run it with the read-only reader credentials,
e.g. AWS_PROFILE=hast-reader. The bucket defaults to $HAST_BUCKET, the variable the
cloud scripts use for the uploader's bucket. Examples:

    hast-read --output all.csv                       # every site, every date
    hast-read --site lab --from 2026-11-26 --to 2026-11-27 --node 3 --node 7
    hast-read --bucket my-bucket --site lab --exclude-node 5 --output lab.csv
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import TextIO

from .reader import find_readings
from .record import FIELDS, Record
from .store import StoreError

MIN_NODE = 1
MAX_NODE = 15  # IC-005: leaf nodes are addressed 1-15
DEFAULT_WORKERS = 16
MAX_WORKERS = 64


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


def node_number(text: str) -> int:
    """Parse a leaf node number, which must be 1-15 (IC-005)."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a node number: {text!r}") from None
    if not MIN_NODE <= value <= MAX_NODE:
        raise argparse.ArgumentTypeError(f"node must be {MIN_NODE}-{MAX_NODE}, got {value}")
    return value


def worker_count(text: str) -> int:
    """Parse the number of concurrent fetches, which must be 1-64."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not 1 <= value <= MAX_WORKERS:
        raise argparse.ArgumentTypeError(f"workers must be 1-{MAX_WORKERS}, got {value}")
    return value


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse and check command-line arguments; exit with status 2 on a usage error.

    On return, args.bucket is set (from --bucket or $HAST_BUCKET), and args.first and
    args.last are the date bounds to read (None means unbounded).
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--bucket", metavar="NAME", help="bucket holding the readings (default: $HAST_BUCKET)"
    )
    parser.add_argument("--site", metavar="NAME", help="only this site (default: every site)")
    parser.add_argument(
        "--from",
        dest="first",
        metavar="YYYY-MM-DD",
        type=date.fromisoformat,
        help="first UTC date, YYYY-MM-DD (default: earliest; alone: only that date)",
    )
    parser.add_argument(
        "--to",
        dest="last",
        metavar="YYYY-MM-DD",
        type=date.fromisoformat,
        help="last UTC date, YYYY-MM-DD (default: latest, or --from if given)",
    )
    nodes = parser.add_mutually_exclusive_group()
    nodes.add_argument(
        "--node",
        dest="nodes",
        metavar="N",
        action="append",
        type=node_number,
        help="only this leaf node (1-15); repeat for several; needs --site",
    )
    nodes.add_argument(
        "--exclude-node",
        dest="exclude_nodes",
        metavar="N",
        action="append",
        type=node_number,
        help="skip this leaf node (1-15); repeat for several; needs --site",
    )
    parser.add_argument("--format", choices=("csv", "jsonl"), default="csv")
    parser.add_argument(
        "--output", type=Path, metavar="FILE", help="write to this file instead of standard output"
    )
    parser.add_argument(
        "--workers",
        type=worker_count,
        default=DEFAULT_WORKERS,
        metavar="N",
        help=f"readings to fetch at once, 1-{MAX_WORKERS} (default: {DEFAULT_WORKERS})",
    )
    args = parser.parse_args(argv)

    args.bucket = args.bucket or os.environ.get("HAST_BUCKET")
    if not args.bucket:
        parser.error("no bucket: give --bucket or set HAST_BUCKET")
    if (args.nodes or args.exclude_nodes) and args.site is None:
        parser.error("--node and --exclude-node need --site")
    if args.first is not None and args.last is None:
        args.last = args.first  # --from alone keeps its original meaning: that date only
    return args


def main(argv: list[str] | None = None) -> int:
    """Entry point for the hast-read command; returns the exit status.

    Returns 0 on success and 1 if the store can't be read or the output file can't be
    written. The output file is created only after every reading has been read, so a
    store error never leaves an empty or partial file.
    """
    args = parse_args(argv)
    from .s3_store import S3Store  # provider adapter, loaded only when actually reading

    try:
        records = find_readings(
            S3Store(args.bucket, max_connections=args.workers),
            args.site,
            args.first,
            args.last,
            nodes=args.nodes,
            exclude_nodes=args.exclude_nodes,
            workers=args.workers,
        )
    except StoreError as err:
        print(f"hast-read: can't read s3://{args.bucket}: {err}", file=sys.stderr)
        return 1

    if args.output is None:
        count = write_records(records, args.format, sys.stdout)
    else:
        try:
            with args.output.open("w", encoding="utf-8", newline="") as out:
                count = write_records(records, args.format, out)
        except OSError as err:
            print(f"hast-read: can't write {args.output}: {err}", file=sys.stderr)
            return 1
    print(f"{count} readings", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
