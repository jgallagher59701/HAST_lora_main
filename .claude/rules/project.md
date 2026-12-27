# Project: HAST_lora_main

**What this project is:** Firmware for the HAST soil-sensor main node (Feather
M0/SAMD21 + LoRa): receives leaf-node readings, logs to SD/serial/TFT, serves
network time; plus host and cloud Python tooling that forwards readings to a web
object store.

**Where the code lives:**
- `src/`, `include/` — main-node firmware (`main-node.cc` is the sketch; `SdLogger`,
  `TFTFormat` are the hardware-free logic built into the native tests).
- `lib/soil_sensor_common/` — the shared leaf/main wire protocol, a pinned **git
  submodule** shared with `HAST_leaf_node` (IC-007). Don't edit it here in isolation.
- `test/native/` — Unity tests for `env:native`.
- `host/` — Python package `hast_ingest`: reads the main node's serial output and
  forwards readings (`hast-forward`, `hast-read`).
- `cloud/` — Python package `hast_cloud` and `cloud/scripts/`: AWS POC ingest
  (Lambda → S3) infrastructure.
- `scripts/` — PlatformIO extra scripts (`build_epoch.py`) and their pytest tests.
- `PyNodeLog.py` — standalone serial-capture script; stays at the repo root (FR-015).
- `DS3231-set-time/` — separate companion utility for setting the RTC.
- Not code: `test_data*.csv`, `phase6.csv` at the root are captured data.

**Issue tracker:** `github jgallagher59701/HAST_lora_main, mirror: BUG, FEAT`

**Branch names:** `jhrg/<slug>` (e.g. `jhrg/sd-debug-log`)

## Platform choices

### platformio
- Target board / MCU: Adafruit Feather M0 LoRa (SAMD21, 32 KB RAM —
  **RAM-constrained**, so no allocation after `setup()`). This is the only active
  target (IC-001). `zeroUSB`/`debugZeroUSB` (RocketScream) and `esp12e` (ESP8266)
  envs exist but aren't maintained targets (NFR-008, NFR-009 are `Proposed`).

### python
- Minimum Python: 3.11 (`requires-python = ">=3.11"` in both packages). Code deployed
  to a cloud function runtime pins the same minor version there.
- Interpreters & platforms: CPython 3.11 on the macOS dev machine; TBD beyond that.
- Environment/dependency tool: pip + venv (`python3 -m venv .venv`, git-ignored).
- Package names: `hast_ingest` (`host/`), `hast_cloud` (`cloud/`). Each has its own
  `pyproject.toml`; packages sit directly in the package dir, not under `src/`.
- Lock file: TBD — currently dependencies are pinned exactly in `pyproject.toml`.
- Type checker: TBD.
- Test command: `python3 -m pytest` from `host/`, `cloud/`, or (for
  `scripts/tests/`) the repo root.
- Baseline update mechanism: TBD.
- Coverage gate: TBD.
- Docstring style: TBD.

## Repo quirks

- **Firmware build:** `pio run` (default env `adafruit_feather_m0`); `pio run -e
  <env>` for others. The pinout is chosen by the `FEATHER_M0` / `ROCKET_SCREAM` /
  `BUILD_ESP8266_NODEMCU` flags in `[common_env_data]`, not by the env name — they
  must agree with the env being built.
- **Native tests:** `pio test -e native`. Needs `pio platform install native` once,
  and the local lib needs its `library.json` (see `test/README`). Only host-safe
  sources are compiled in (`build_src_filter` in `[env:native]`); add a new logic file
  there when it gets tests. `SUPPORT_JOIN` is defined only for native.
- **Static analysis:** `pio check` with `check_skip_packages = yes` (cppcheck can't
  preprocess the SAM CMSIS headers).
- **Known broken:** the `zeroUSB` build fails (BUG-003).
- **Clone with submodules:** `git submodule update --init` for
  `lib/soil_sensor_common`.
- **Clock:** the RTC holds UTC (FR-019, ADR-002). `ADJUST_TIME=1` uses
  `BUILD_EPOCH_UTC` from `scripts/build_epoch.py`; see the comment in `main-node.cc`
  for the two-flash procedure.
- **Python conventions carried over:** cloud-provider SDKs (`boto3`, …) are imported
  only in storage adapters (IC-010); no secrets, credentialed URLs, or
  machine-specific serial ports in the repo (commit an `*.example` config, e.g.
  `host/forwarder.example.toml`); tests never touch real hardware or real cloud
  accounts (use fixtures and `moto`); cloud infrastructure is created by idempotent,
  documented CLI scripts in `cloud/scripts/`, not the web console.
- PRs target `main`.
- `ai-docs/` and `ai-plans/` are tracked in git. `link-swe-claude.sh` adds them to
  `.git/info/exclude`; if it's re-run, remove those lines again.
