# Bugfix Plan: Main node's SD log holds only the boot header

**Bug:** BUG-002
**Status:** Done
**Created:** 2026-11-29

## Summary

Over a 29 h run the main node printed ~150 `Data:` readings, but `Sensor_data.csv`
holds only the header that `setup()` writes, and serial showed no
`Failed to log data` line. The root cause is not yet pinned down. The code path does
show two defects that make any SD failure invisible: `log_data()` never checks
whether the write or `close()` worked, and after one give-up it skips every later
write silently until reboot. The plan starts with a bench check to name the failure
(Phase 0), then makes failures visible and recoverable (Phases 1-2), which is needed
whatever Phase 0 finds, then fixes the cause Phase 0 identifies (Phase 3).

## Root cause

Found (Phase 0, 2026-11-30): the original SD card misbehaves on the shared SPI
bus. SPI traffic to the RFM95 while the card is deselected leaves it unable to
read sectors until it is re-initialized, so every append after the radio starts
fails; a different card works in the same hardware. `log_data()` ignores the
failed `println()` and the "ok" `close()`, so the loss was silent. Full analysis in `ai-docs/bugs/BUG-LOG.md` (BUG-002). In short:

- `log_data()` (`src/main-node.cc:196`) reports failure only when `file.open()`
  fails. `file.println()` and `file.close()` results are ignored. The data, the
  directory entry (file size) and the FAT are written to the card in `close()`, so a
  failed `close()` drops the reading with no message and can leave the file size at
  the header's length.
- Every give-up path sets `sd_card_status = false`, and the guard at the top of
  `log_data()` then returns silently for every later reading until reboot. This
  contradicts NFR-004 ("giving up on that write").
- `noInterrupts()` around SD calls is not the cause (SdFat's SPI is polled), but it
  freezes `millis()`, so SdFat's timeouts can't fire: a busy card hangs the node
  instead of returning an error.
- Leading hypotheses: **H1** `open()` works and `close()` fails silently on every
  write after boot; **H2** the card failed at the run's boot and the one header is
  from an earlier boot. Radio-interrupt and chip-select contention were checked and
  look unlikely.

## Related requirements / constraints

- **FR-002** (Implemented, Must): log each `data_message` to the SD card. Violated.
- **FR-003, FR-005** (Implemented, Should): text and `time_request` logging share
  `log_data()`, so they fail the same way.
- **UC-001** step 6, exception flow and postcondition.
- **FR-010** (latched LED on SD fault), **FR-011** / **NFR-004** (re-init and retry
  once, then skip that write): the code latches the LED and retries only for a failed
  `open()`, and skips all later writes, not just the failed one.
- **IC-006**: SdFat, RadioHead and the Adafruit TFT libraries stay; the fix works
  within them.
- No ADR covers SD logging. Nothing in `ai-docs/deep-dives/` covers it.

## Fix approach

### Phase 0 — Bench check: name the failure (BUG-002)

No firmware change for steps 1-4.

1. Copy the card's current `Sensor_data.csv` aside (keep it as evidence, and count
   its `# Start Log` lines: more than one means several boots wrote to it). Put the
   card back with the file deleted.
2. With `hast-forward` (or `pio device monitor`) attached, press reset. Save the
   banner: `Initializing SD card... OK` or ` Couldn't init the SD Card` plus SdFat's
   error code. Note whether LED 13 stays lit.
3. Wait for 2-3 `Data:` readings (or reset a leaf node to get a time request
   quickly). Note any `Failed to log data` line.
4. Power down, read the card.
   - Header + readings → not reproducible on demand. Repeat the check after the node
     has run for a few hours; touch-test (ESD) is not required. Points to H2 or a
     later-onset H1.
   - Header only, `OK` banner, no `Failed` line → H1, reproducible. Go to step 5.
   - No file, ` Couldn't init` banner → card or wiring problem at boot; H2.
5. **Diagnostic build (temporary, not merged):** in `log_data()`, print the result of
   `file.println()`, `file.getWriteError()`, `file.close()`, `file.fileSize()` before
   close, and `sd.card()->errorCode()` / `errorData()` after a failure. A second
   variant moves `write_header()` to after `rf95_manager.init()` and the TFT setup:
   if the header then fails too, the radio's `SPI.begin()` re-init (or bus state it
   leaves) is implicated.

Record the result in BUG-002's Root cause before starting Phase 3.

**Steps 1-4 result (2026-11-29):** `Initializing SD card... OK`, LED 13 not lit,
header only after one reading. H1, reproducible on the first reading after boot.
H2 is ruled out. LED 13 off means `open()` succeeded, so the loss is in
`println()` or `close()`. Next is step 5, refined:

- **5a, instrument `log_data()`:** print `open()`'s result, `println()`'s return
  (bytes), `file.getWriteError()`, `file.curPosition()` and `file.fileSize()`
  before `close()`, `close()`'s result, and on any failure
  `sd.card()->errorCode()` / `errorData()` (SdFat 2.2.2 error codes are in
  `SdCard/SdCardInfo.h`).
- **5b, append before the radio starts:** in `setup()`, call `log_data(FILE_NAME,
  "# setup append test")` right after `write_header()` and before
  `rf95_manager.init()`. If that line is missing from the card, the append path
  itself fails (the first append reads the partly-filled sector before writing,
  which the header write never does), independent of the radio. If it is
  present, the radio's init or traffic is implicated: go to 5c.
- **5c, header after the radio:** move `write_header()` to after
  `rf95_manager.init()`. If the header now fails too, the radio's
  `SPI.begin()` re-init or the bus state it leaves breaks SdFat writes.

Run 5a with 5b in one build; 5c only if 5b passes. This build is diagnostic and
not merged.

**5a+5b result (2026-11-30):** 5b passed (the setup append test is on the card,
`close` ok, size 210). After radio init every write failed: `println` 0 bytes,
file read error, `close` "ok", card error 0x0C (CMD18, read) with R1 0x24 then
0x09 (illegal command / address error, then idle / CRC error). So the append
path is fine, and once the radio is active the card rejects the read that
precedes each append. The R1 bits point to the card receiving corrupted or
foreign command bytes, most likely the radio's SPI traffic reaching a card whose
CS is not held high. 5c is replaced by:

- **5c', append after radio init, in `setup()`:** repeat the append test right
  after `rf95_manager.init()` and the `rf95.set*()` calls, before any packet
  is received or sent. Fails → any radio SPI traffic (init's register access)
  upsets the card: a CS/bus problem. Passes → it's tied to RX/TX activity
  (power on TX, or the ISR).
- **5d, re-init before each write:** in `log_data()`, call
  `sd.begin(SD_CS, SPI_HALF_SPEED)` before `file.open()`. If writes then
  succeed, re-init recovers the card after radio traffic. That supports
  Phase 1's retry as a working mitigation even before the cause is fixed.
- **Hardware check:** with the node idle, measure the card's CS at the socket
  (should be 3.3 V) and check continuity from Feather pin 10 to the breakout's
  CS. Note which SD breakout is used and whether it has its own pull-up or
  level shifter.

**5c'/5d result (2026-11-30):** 5c' failed: right after radio init, with no
packets yet, the append's sector read failed (card error 0x19, bad read token:
the card returned 0x00 instead of 0xFE). 5d worked: with `sd.begin()` before
each write, both the time request and the data message were written. So radio
init alone upsets the card, and re-initializing the card recovers it.

Remaining Phase 0 checks, to choose the Phase 3 fix:

- **5e, re-init once after radio init:** drop 5d's per-write re-init; instead
  call `sd.begin()` once in `setup()` after `rf95_manager.init()`, then run for a
  few readings. All readings logged → only radio init upsets the card, and
  starting the SD card after the radio is enough for the firmware side. Readings
  lost after RX/TX → every radio transaction can upset the card, which points
  firmly at CS wiring, and the hardware must be fixed (Phase 1's retry would
  only be a stopgap that re-inits on every write).
- **5f, reset pulse vs SPI traffic (only if 5e is ambiguous):** in `setup()`
  before radio init, pulse `RFM95_RST` alone (no `rf95_manager.init()`), then
  run the append test.
- **Meter check (unchanged):** the card's CS at the socket with the node idle,
  and continuity from Feather pin 10. Result (2026-11-30): connected, 3.3 V at idle.

**5e result (2026-11-30):** one re-init after radio init fixed the setup append,
but the first write after a received and acknowledged packet failed again
(CMD18, R1 0x09: idle + CRC error). Ongoing radio activity upsets the card, not
only radio init. 5f (reset pulse alone) is dropped, because RX/ACK traffic
without a reset also does it. Next:

- **Meter check 2 (power off):** continuity between the card's CS and Feather
  pin 8 (the radio's CS) — must be open. Also check the card's CS against the
  other nearby pins (4, 3, 5, 6, 9) and that its SCK/MOSI/MISO go only to the
  SPI pins.
  Result (2026-11-30, user): no continuity between the card's CS / pin 10 and
  any other pin, including every RFM95 pin on the board (pin 8 itself isn't
  broken out). A static CS bridge is ruled out.
- **5g, radio SPI traffic alone:** in `setup()`, before radio init and right
  after the first append test, read the RFM95 version register by hand
  (`SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0))`, pin 8
  low, `SPI.transfer(0x42)`, `SPI.transfer(0)`, pin 8 high,
  `endTransaction()`), then run the append test. Fails → any SPI transaction to
  the radio reaches the card: a CS/bus wiring fault. Works → the trigger is
  radio power or reset, not the SPI traffic.
  Result (2026-11-30): version 0x12 read back, and the following append
  **failed** (CMD18, R1 0x09). Any SPI traffic addressed to the radio upsets the
  card; a bus/hardware fault.
- **Swap tests (cheapest next step):** repeat the 5g build with (1) a different
  SD card, preferably another brand, then (2) a different SD breakout or socket.
  If the problem follows the card, replace the card (and note the brand/model to
  avoid); if it follows the breakout, replace or rework it.
  Result (2026-11-30): **with a different SD card, every append worked**, including
  after the radio reads, after radio init without re-init, and after RX/ACK in
  the loop. The fault follows the card. Phase 0 is complete; the breakout swap
  and scope check aren't needed.
- **Definitive, if a logic analyzer or scope is available:** watch the card's
  CS (at the socket) and pin 8 together during a radio transaction.

### Phase 1 — Make every SD failure visible and per-write (FR-002, FR-010, FR-011, NFR-004, BUG-002)

Applies regardless of Phase 0's outcome.

1. **Move the logging policy into hardware-free code** (CLAUDE.md: logic outside
   `Arduino.h`). Add a small `SdLogger` in `lib/` (or `src/sd_logger.{h,cc}`) that
   talks to an abstract sink: `open_append(name)`, `write_line(text)` (returns bytes
   written), `close()` (returns bool), `reinit()` (returns bool), `error_code()`.
   `main-node.cc` gets a thin adapter that implements the sink with SdFat.
2. **Treat a failed write or close as a failure**, exactly like a failed open:
   check `write_line()`'s byte count and `close()`'s result; on failure, re-init and
   retry the whole open-write-close once (NFR-004).
3. **Report each failure** on serial with the step that failed and SdFat's error
   code, e.g. `SD log failed at close, error 0x..; re-init and retry` and
   `SD log: reading not saved`. Latch the LED (FR-010).
4. **Skip only that write.** Remove the permanent `sd_card_status = false` give-up.
   If the card didn't start at boot or the last write failed, the next write first
   tries `reinit()`; if it still fails, print one `SD log: card unavailable, reading
   not saved` line per skipped reading (readings arrive a few per hour per node, so
   this doesn't flood serial). This keeps the loop running (UC-001 exception flow)
   and recovers automatically if the card comes back.
5. `write_header()` uses the same sink and policy.

### Phase 2 — Remove `noInterrupts()` around SD calls (NFR-004, BUG-002)

Delete the `noInterrupts()`/`interrupts()` pairs in `write_header()` and
`log_data()`. With interrupts off, `millis()` stops and SdFat's `Timeout` never
expires, so a wedged card hangs the node instead of producing the error Phase 1
reports. The radio's interrupt is already masked during SPI transactions because
`RH_RF95::init()` calls `spiUsingInterrupt()`, and `log_data()` runs with the radio
idle after the ACK is sent. Not a cause of BUG-002, but it blocks Phase 1 from
reporting a timeout, which is why it is in this fix and not a separate task.

### Phase 3 — Fix the cause found in Phase 0 (BUG-002, FR-002)

**Outcome (2026-11-30): replace the SD card.** The fault follows the card. The bad
card is a Swissbit 2 GB microSD (recorded in BUG-002 so it isn't reused); the
replacement, a SanDisk Ultra 16 GB, stays in the main node. No firmware change is needed for the cause
itself. Phases 1-2 still matter: a card that misbehaves the same way in the
field must produce an error and the fault LED, and recover by re-init, rather
than lose readings silently. Phase 1's re-init-and-retry would have saved every
reading with the original card (5d).

Candidates that were considered before the swap test (kept for the record):

- ~~Radio init upsets the card once: start the SD card after the radio.~~ Ruled
  out by 5e (2026-11-30): RX/ACK traffic upsets it too.
- Every bus transaction to another device upsets the card (5e, 5g): find and fix
  the hardware fault (swap tests, scope). A further hardware option, if no part
  is at fault: put the SD card on its own SPI bus (the SAMD21 has spare
  SERCOMs). That is a hardware change and needs its own decision. Until then, Phase 1's re-init-and-retry is a working
  stopgap (5d showed every write succeeds after a re-init). If no wiring
  fault is found, consider making re-init before every write the permanent
  firmware behavior, and record that decision in an ADR.
- H1 tied to power/contact on the breadboard: a hardware change (wiring, decoupling
  near the card socket), recorded in the BUG entry; Phases 1-2 make recurrences
  visible and self-recovering.
- H2 (card didn't start at boot): Phase 1 step 4's retry-on-next-write already
  recovers once the card responds; no extra code.

If Phase 3 needs a firmware change beyond these, revise this plan first.

**Why this scope:**
- *Narrower* (only fixing whatever Phase 0 finds) leaves the next SD failure as
  silent as this one, and a permanent give-up after one bad write would still lose
  every later reading.
- *Broader* (SD backfill to the cloud, buffering readings in RAM/flash while the
  card is down, per-device status LEDs) are new capability without a requirement.
  Backfill is already noted as outside `ai-plans/s3-ingest-poc-plan.md`; it would need
  `/new-requirement`.

## Regression risk

- Retrying `reinit()` on every write while the card is absent adds `sd.begin()` time
  (up to SdFat's init timeout, ~2 s) to each reading's handling. The leaf's ACK is
  already sent by then, so the radio exchange isn't affected, but the TFT update is
  delayed. Acceptable at a few readings per hour; Phase 1 could back off (e.g. retry
  at most once a minute) if bench timing shows a problem.
- Removing `noInterrupts()`: the RFM95 ISR could in principle run mid-SD-transfer
  if the radio interrupt is not masked by the SPI library. Verified in code above;
  confirm on the bench by receiving during a write (Verification 4).
- Serial output gains new `SD log` lines. The forwarder ignores lines that don't
  start with `Data:` and `PyNodeLog.py` logs all lines, so neither breaks.
- The CSV format doesn't change.

## Verification

1. **Native unit tests** (`pio test -e native`) for `SdLogger` with a fake sink:
   - close fails once → logger re-inits, retries, line is written, failure reported;
   - close fails twice → that line is reported as not saved, and the *next* line is
     still attempted and written (regression test for the permanent give-up; fails
     against the current `log_data()` logic as ported);
   - card unavailable at boot → each write tries re-init; writes resume once the fake
     card comes back;
   - write returns a short byte count → treated as a failure.
2. `pio run -e adafruit_feather_m0` builds; `pio check` clean; `clang-format` applied.
3. **Bench, BUG-002 reproduction steps:** fresh card, reset with serial captured,
   2-3 readings, pull card → header plus one CSV line per `Data:` line, text message
   and time request printed on serial.
4. **Fault injection on the bench:** pull the card while running → `SD log` failure
   lines on serial, LED latched, node keeps receiving; reinsert → logging resumes
   without a reset.
5. **Soak:** a ≥24 h run with the forwarder; the SD line count matches the store count
   for the run (the comparison Phase 6 of `ai-plans/s3-ingest-poc-plan.md` couldn't make).

## Open questions

- (Answered 2026-12-01: failing card Swissbit 2 GB microSD; replacement
  SanDisk Ultra 16 GB.)
- Should the card type be written down (e.g. an IC or a note in the hardware
  docs) so a field unit doesn't get a card that misbehaves on a shared bus?
- (Answered 2026-11-30: the card is on a separate Adafruit microSD breakout on
  CS 10.)

## Work log

- 2026-11-30 — Phase 1 implemented (diagnostic code discarded first):
  - `include/SdLogger.h`, `src/SdLogger.cc`: hardware-free policy behind a
    `LogSink` interface. Each line is one open-write-close; a failed open, a
    short or erroring write, or a failed close is a failure; re-init and retry
    once; on a second failure skip only that line and re-init before the next
    one; a card down at boot is re-inited before each line until it responds.
  - `src/main-node.cc`: `SdFatSink` adapter (`println()` must return the full
    length + 2 with no file error); `log_data()` and `write_header()` go
    through `SdLogger`; `report_sd_log_result()` prints `SD log: <step> failed
    (card error 0x.., file error 0x..); ...` and latches the LED for any
    failure, recovered or not (FR-010). The permanent `sd_card_status = false`
    give-up is gone. `noInterrupts()` pairs kept inside the adapter (Phase 2).
  - `platformio.ini`: `SdLogger.cc` added to the native build.
  - Checks: `test/native/test_sd_logger` (8 tests) and the existing native
    tests pass (12/12); `pio run -e adafruit_feather_m0` builds; `pio check`
    adds only `unusedFunction` style notes for the virtual adapter methods
    (cppcheck doesn't follow virtual calls), and the two medium printf notes
    are pre-existing in `send_response()`. No `.clang-format` is committed in
    the repo, so no formatter was run.
  - Not yet done: bench verification (Verification 3-4), Phase 2.
- 2026-12-01 — Phase 1 bench check (firmware `75acdb5`, user):
  - Original (bad) card: the first write after radio traffic failed on each
    line and printed `SD log: write failed (card error 0x0c, file error 0x01);
    card re-initialized, line saved on retry.` for the time request and for the
    data message. Both lines are on the card after a fresh header. LED 13
    state not reported.
  - Replacement card: no `SD log:` lines; header, the time request and the data
    message are on the card.
  - Verification 3 passes; the bad-card run shows the Phase 1 retry recovers
    every line that BUG-002 lost. Not yet run: Verification 4's card-pull
    test, the soak (Verification 5), and Phase 2.
- 2026-12-01 — Phase 2 implemented: removed the `noInterrupts()`/`interrupts()`
  pairs from `SdFatSink` in `src/main-node.cc` (the last ones around SD calls),
  with a comment saying why. Firmware builds; native tests pass (12/12). Needs
  a bench check (Verification 3-4) on the new build.
- 2026-12-01 — LED check (firmware `75acdb5`, user): with the bad card LED 13
  stays lit after the recovered write failures (FR-010). With the good card,
  after a reset, readings are logged and the LED is off. (An earlier report of
  the LED lit with the good card came from swapping cards without a reset, so
  the latch from the bad-card run was still set, as designed.)
- 2026-12-01 — Phase 2 bench check (firmware `1d8bb4e`, user): card-pull test
  passed: with the card removed the node kept running and receiving, and
  logging resumed after reinserting the card, without a reset (Verification 4).
  Remaining: the ≥24 h soak with the forwarder (Verification 5) and the bad
  card's brand/model for BUG-002.
