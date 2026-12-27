# Bugfix Plan: Forwarder terminal shows raw ×100 values with real-unit labels

**Bug:** BUG-001
**Status:** Draft
**Created:** 2026-11-29

## Summary

`hast-forward` echoes each serial line to the terminal before parsing it. For a
`Data:` line, the battery, temperature and RH values in that line are raw ×100
integers labeled `v`, `C` and `%`. The uploaded record is already in real units, so
the terminal suggests a scaling bug that isn't there. The fix: for each `Data:` line
that parses, print the parsed record in real units instead of the raw line.

## Root cause

`run()` in `host/hast_ingest/forward_cli.py:54` prints the raw line, and then
`forwarder.accept_line()` (line 55) parses it. The raw text comes from
`data_message_to_string(..., pretty=true)` in the `soil_sensor_common` submodule,
which prints ×100 integers next to unit labels. `parse_line`
(`host/hast_ingest/parser.py:62-65`) divides by 100, and the ingest Lambda stores the
JSON unchanged. Uploaded data is correct; only the echo is misleading. Full entry in
`ai-docs/bugs/BUG-LOG.md`.

## Related requirements / constraints

- **FR-017** (Proposed): forwards each reading to the cloud store. Not violated, because
  stored values are correct. It is the context the terminal output serves.
- **No requirement covers the forwarder's terminal output.** The expected behavior in
  BUG-001 was never written down. If you want it pinned down, `/new-requirement` could
  add an Observability NFR (e.g. "forwarder console shows readings in the units that
  are stored"). That is optional for this fix.
- **IC-007:** the firmware's misleading labels live in the shared `soil_sensor_common`
  submodule. Changing that text would mean a coordinated change in both repos and
  would also break the parser regex (see the IC-007 tension already noted in
  `ai-plans/s3-ingest-poc-plan.md`). That is why this fix stays on the host side.
- **FR-015:** `PyNodeLog.py` also logs raw lines, but to CSV as a raw serial log,
  which is its stated purpose. It is not touched.

## Fix approach

1. **Keep formatting a pure function** (Python conventions: logic without I/O). Add
   `format_reading(record: Record) -> str` to `host/hast_ingest/record.py`. It returns
   a one-line summary in real units, keeping the firmware's field order so it reads
   like the line it replaces, e.g.
   `Data: site: lab, node: 10, message: 5, time: 1795703020, Vbat 3.98 V, Tx dur 301 ms, T: -0.66 C, RH: 99.99 %, status: 0x00`.
   Battery, temperature and RH use two decimals (`:.2f`), matching the ×100
   resolution. (BUG-001)
2. **Have `Forwarder.accept_line()` return the parsed `Record`** when the line parsed,
   and `None` otherwise. Its spooling and counting behavior doesn't change, and existing
   callers that ignore the return value keep working. (BUG-001)
3. **Change the echo in `forward_cli.run()`:** call `accept_line` first. If it returns
   a record, print `format_reading(record)`. Otherwise print the raw line as today.
   Non-`Data:` lines (link metrics, time requests, boot banner) and `Data:` lines that
   fail to parse still echo raw, so diagnostics aren't lost, and a bad line still gets
   the existing `skipped line` warning. (BUG-001)

**Why this scope:**
- *Narrower* options don't remove the confusion: tagging the raw line with
  "(raw ×100)", or printing both raw and scaled, still puts `-66 C` on screen.
- *Broader* options change the firmware's `Data:` text in `soil_sensor_common`. That
  crosses IC-007, breaks the parser and fixtures, and changes the SD log and
  `PyNodeLog.py` CSV format. That is a separate decision (the framed machine-readable
  output already noted as needing its own requirement), not a display bugfix.
- The raw firmware line is still available on the SD card and through `PyNodeLog.py`.

## Regression risk

- `accept_line` return-type change: low risk. Check `host/tests/test_forwarder.py`,
  the only other caller.
- Output ordering: the echo now comes after the record is spooled instead of before.
  This makes no practical difference for a terminal display.
- Anyone who greps the forwarder's terminal output for the firmware's exact `Data:`
  text will see a different format for good lines. Nothing in the repo does this
  (`hast-read` and the parser read S3 and serial, not forwarder stdout).
- No change to the record, the upload, the Lambda or the firmware, so stored data
  isn't affected.

## Verification

1. **Regression test (fails before, passes after)** in `host/tests/test_parser.py` or
   a new `host/tests/test_display.py`: parse the existing fixture line
   `... T: -250 C, RH: 9999 %, ...` from `host/tests/fixtures/serial_capture.txt`,
   then assert that `format_reading(record)` contains `T: -2.50 C` and `RH: 99.99 %`
   and does not contain `9999`. Add the BUG-001 example (`T: -66`) and assert `T: -0.66 C`.
   Both fail before the fix because `format_reading` doesn't exist.
2. Add a test to `host/tests/test_forwarder.py`: `accept_line` returns the `Record` for a
   valid `Data:` line and `None` for a non-`Data:` line and for a malformed one.
3. `pytest` from `host/` passes; `ruff format --check` and `ruff check` are clean.
4. **Bench check, using the BUG-001 reproduction steps:** run
   `hast-forward host/forwarder.toml` from the repo `.venv` with the main node
   connected. Confirm that a lab node's reading prints as `T: <x.xx> C, RH: <yy.yy> %`
   and that link-metric lines still print raw. Optionally confirm the stored object
   matches with `AWS_PROFILE=hast-reader hast-read --bucket <bucket> --site lab --from <today> --format jsonl`.

## Open questions

- None blocking. Optional: should the forwarder's console format be captured as a
  requirement (via `/new-requirement`) so a future change can be checked against it?
