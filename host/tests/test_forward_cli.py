"""Tests for the forwarder's config loading."""

from pathlib import Path

import pytest

from hast_ingest.forward_cli import load_config

EXAMPLE = Path(__file__).parents[1] / "forwarder.example.toml"


def test_example_config_loads_with_defaults(tmp_path):
    config = load_config(EXAMPLE)
    assert config["baud"] == 115200
    assert config["spool_dir"] == "spool"
    assert config["endpoint"].startswith("https://")


def test_missing_required_keys_exit(tmp_path):
    path = tmp_path / "bad.toml"
    path.write_text('serial_port = "/dev/x"\n')
    with pytest.raises(SystemExit, match="missing endpoint, token"):
        load_config(path)
