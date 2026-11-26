"""hast-forward: read the main node's USB serial output and forward readings (FR-017).

Usage: hast-forward [config.toml]   (default: forwarder.toml in the current directory)
"""

from __future__ import annotations

import logging
import sys
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import serial

from .forwarder import Forwarder
from .spool import Spool
from .uplink import HttpUplink

logger = logging.getLogger("hast-forward")
REQUIRED = ("serial_port", "endpoint", "token")
RECONNECT_DELAY_S = 5.0
STATUS_INTERVAL_S = 600.0


def load_config(path: Path) -> dict:
    """Read the TOML config and fill in defaults; exit with a message if invalid."""
    with path.open("rb") as f:
        config = tomllib.load(f)
    missing = [k for k in REQUIRED if not config.get(k)]
    if missing:
        sys.exit(f"{path}: missing {', '.join(missing)}")
    config.setdefault("baud", 115200)
    config.setdefault("spool_dir", "spool")
    return config


def run(config: dict) -> None:
    """Forward readings until interrupted, reconnecting to the serial port as needed."""
    forwarder = Forwarder(
        Spool(Path(config["spool_dir"])), HttpUplink(config["endpoint"], config["token"])
    )
    logger.info("forwarding %s -> %s", config["serial_port"], config["endpoint"])
    next_status = time.monotonic() + STATUS_INTERVAL_S
    while True:
        try:
            with serial.Serial(config["serial_port"], config["baud"], timeout=1) as port:
                logger.info("serial port open")
                while True:
                    raw = port.readline()
                    if raw:
                        line = raw.decode("utf-8", errors="replace")
                        print(line, end="" if line.endswith("\n") else "\n", flush=True)
                        forwarder.accept_line(line, datetime.now(UTC))
                    forwarder.flush(time.monotonic())
                    if time.monotonic() >= next_status:
                        logger.info(
                            "%s, pending=%d", forwarder.stats, len(forwarder.spool.pending())
                        )
                        next_status = time.monotonic() + STATUS_INTERVAL_S
        except serial.SerialException as err:
            logger.warning(
                "serial port unavailable (%s); retrying in %.0f s", err, RECONNECT_DELAY_S
            )
            forwarder.flush(time.monotonic())
            time.sleep(RECONNECT_DELAY_S)


def main() -> None:
    """Entry point for the hast-forward command."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "forwarder.toml")
    if not path.exists():
        sys.exit(f"{path} not found; copy forwarder.example.toml and edit it")
    try:
        run(load_config(path))
    except KeyboardInterrupt:
        logger.info("stopped")


if __name__ == "__main__":
    main()
