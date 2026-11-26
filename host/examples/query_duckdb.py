"""Query stored readings with DuckDB, independently of the HAST code (FR-018, UC-003).

Shows that ordinary tools can read the store: site, date and node come from the
key=value path segments (ADR-002) as columns.

    python query_duckdb.py s3://<bucket>      # needs AWS credentials (e.g. AWS_PROFILE)
    python query_duckdb.py /path/to/a/copy     # a local copy of the same layout
"""

from __future__ import annotations

import sys

import duckdb


def readings_glob(root: str) -> str:
    """Return the glob matching every stored reading under a store root."""
    return f"{root.rstrip('/')}/readings/site=*/date=*/node=*/*.json"


def connect(root: str) -> duckdb.DuckDBPyConnection:
    """Open DuckDB; for s3:// roots, load S3 support and the AWS credential chain."""
    con = duckdb.connect()
    if root.startswith("s3://"):
        con.execute("INSTALL httpfs; LOAD httpfs; INSTALL aws; LOAD aws;")
        con.execute("CREATE SECRET hast (TYPE s3, PROVIDER credential_chain);")
    return con


def daily_summary(con: duckdb.DuckDBPyConnection, root: str) -> list[tuple]:
    """Return (site, date, node, readings, mean temp, mean humidity, min battery) rows."""
    return con.execute(
        f"""
        SELECT site, date, node, count(*) AS readings,
               round(avg(temp_c), 2) AS mean_temp_c,
               round(avg(humidity_pct), 2) AS mean_humidity_pct,
               min(battery_v) AS min_battery_v
        FROM read_json_auto(
            '{readings_glob(root)}',
            hive_partitioning = true,
            hive_types = {{'site': VARCHAR, 'date': DATE, 'node': INTEGER}}
        )
        GROUP BY site, date, node
        ORDER BY site, date, node
        """
    ).fetchall()


def main() -> None:
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    con = connect(root)
    print("site, date, node, readings, mean_temp_c, mean_humidity_pct, min_battery_v")
    for row in daily_summary(con, root):
        print(", ".join(str(v) for v in row))


if __name__ == "__main__":
    main()
