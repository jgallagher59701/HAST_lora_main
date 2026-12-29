<!-- CONTRACT: deviations from intended behavior, tracked from report through root
     cause to fix. Not a duplicate of ai-docs/requirements/ — a bug means something
     already documented (or implicitly assumed) isn't holding true in practice.
     Delete the BUG-EXAMPLE section once you've seen the shape. -->

# Bug Log

Convention: `BUG-###`, sequential, never renumbered. Status: `Open` → `Investigating`
→ `Fix Planned` → `Fixed` → (or `Won't Fix` / `Duplicate of BUG-0XX`). `Open` means
logged with reproduction steps but root cause not yet looked at (`/fix-bug` sets it
at step 4 and moves to `Investigating` at step 5; an entry logged by hand starts here
too). **Only the user sets a bug to `Fixed`** — that's a claim about verified
deployed behavior, not something to self-report from having written a fix plan.

---

## BUG-EXAMPLE — Password reset link accepted after expiry

*(delete this section once you've seen the shape)*

**Severity:** High
**Status:** Fix Planned
**Reported:** YYYY-MM-DD
**Related requirements:** FR-EXAMPLE, UC-EXAMPLE (violates the "time-limited" part of both)
**Fix plan:** `ai-plans/bugfix-reset-link-expiry-plan.md`

**Reproduction steps:**
1. Request a password reset
2. Wait past the stated expiry window (currently 1 hour)
3. Follow the link anyway

**Expected behavior:** Link is rejected with an "expired, request a new one" message
(per FR-EXAMPLE).

**Actual behavior:** Link still succeeds and resets the password.

**Root cause:** Expiry is checked against token creation time using the token's own
embedded claim, but that claim is client-suppliable and never verified against issue
time recorded server-side. *(Fill this in during investigation — leave `TBD` until
actually found in the code, not guessed from symptoms.)*

---

## BUG-001 — Forwarder terminal shows raw ×100 temperature/RH/battery values with real-unit labels

**Severity:** Medium
**Status:** Fix Planned
**Reported:** 2026-11-29
**Related requirements:** FR-017 (context only). No requirement covers the forwarder's
terminal output, so the expected behavior below was never written down.
**Fix plan:** `ai-plans/bugfix-forwarder-raw-echo-plan.md`

**Reproduction steps:**
1. On the dev Mac, run `hast-forward host/forwarder.toml` from the repo `.venv`, with
   the main node connected over USB.
2. Wait for a leaf node's reading. Lab nodes 10/11 read about 1 °C / 99.99 % RH.
3. Look at the `Data:` line the forwarder prints to the terminal.

**Expected behavior:** The terminal shows the reading in the same real units that are
uploaded, e.g. `T: -0.66 C, RH: 99.99 %`. At minimum, it doesn't label ×100 values as
°C and %.

**Actual behavior:** The terminal shows `T: -66 C, RH: 9999 %` (and `Vbat 398 v`), so the
uploaded values look unscaled. They are not: the record sent to the ingest endpoint
has `"temp_c": -0.66, "humidity_pct": 99.99, "battery_v": 3.98`. This was confirmed by
running `parse_line` on the same line in the repo `.venv`. The S3 objects themselves
were not read.

**Root cause:** `run()` in `host/hast_ingest/forward_cli.py:54` prints every serial line
exactly as received, before parsing. The main node's `Data:` line comes from
`data_message_to_string(..., pretty=true)` in the `soil_sensor_common` submodule, which
prints battery, temperature and humidity as raw ×100 integers next to `v`, `C` and `%`
labels. `parse_line` (`host/hast_ingest/parser.py:62-65`) divides by 100 correctly, and
the Lambda stores the posted JSON unchanged (`cloud/hast_cloud/ingest.py`). The upload
path is therefore correct, and only the terminal echo shows the misleading raw line.

---

## BUG-002 — Main node's SD log holds only the boot header; no readings logged over a 29 h run

**Severity:** High
**Status:** Done
**Reported:** 2026-11-29
**Related requirements:** FR-002 (logs each `data_message` to the SD card), FR-003 and
FR-005 (text and `time_request` logging use the same `log_data()` path), UC-001 step 6
and its postcondition. Secondary: NFR-004 / FR-011 / UC-001's exception flow say a
failed write is retried once and then *that write* is skipped; the code instead turns
SD logging off until the next reboot (see Root cause).
**Fix plan:** `ai-plans/bugfix-sd-log-no-readings-plan.md`

**Reproduction steps:**
1. Main node (Feather M0, firmware 1.5, site `lab`, prototype breadboard) with an SD
   card in its slot. Boot it; `setup()` appends `# Start Log` and the column line to
   `Sensor_data.csv`.
2. Leave it receiving from leaf nodes with the host forwarder attached over USB
   (Phase 6 run: 2026-11-28 18:04Z to 2026-11-29 23:11Z, nodes 5, 6, 10, 11, 12).
3. Confirm readings arrive: the serial stream shows `Data:` lines (~150 over the run;
   144 stored in S3).
4. Power down, remove the card, open `Sensor_data.csv` on a computer.

Reproduces on the bench on the first reading after a reset (2026-11-29; see Root
cause), so a 29 h run isn't needed.

**Expected behavior:** One CSV line per received `data_message` (and per text message
and time request) after the header (FR-002, FR-003, FR-005). If a write fails, an
error is printed on serial and the status LED latches (FR-010, FR-011).

**Actual behavior:** The file holds only `# Start Log` and the column line. No
readings. The forwarder output for the run has no `Failed to log data` line
(checked by the user). The boot banner wasn't captured: the main node booted before
the forwarder started and didn't reboot during the run (no startup banner,
continuous RFM95 packet counts). Whether the red status LED (13) was latched is not
recorded.

**Root cause:** Found (2026-11-30). The original SD card misbehaves on a shared SPI bus: traffic to the RFM95 while the card is deselected leaves it unable to read until `sd.begin()` runs again, so every append after the radio starts fails. A different card works. `log_data()` doesn't check `println()`/`close()`, so the loss was silent. Investigation notes follow. Code path read in `src/main-node.cc`; what is
established, ruled out and still open:

- *Established — writes can fail with no message.* `log_data()` (line 196) reports a
  failure only when `file.open()` fails. It ignores the return of `file.println()`
  and `file.close()`. The data reach the card only in `close()` (SdFat `sync()`
  writes the data block, the directory entry with the new file size, and the FAT);
  if that fails, nothing is printed, `sd_card_status` stays true, and the LED isn't
  latched. A failed directory-entry update leaves the file size at the header's
  length, which looks exactly like "header only".
- *Established — after one give-up, every later write is skipped silently until
  reboot.* Both give-up paths in `log_data()` and the one in `write_header()` set
  `sd_card_status = false`; every later `log_data()` returns at its first line with
  no message. Nothing else clears `sd_card_status` after `setup()`. This contradicts
  NFR-004 ("giving up on that write"). With no `Failed to log data` line in the run
  output, this path did not run *during the run*, so it isn't this bug's cause, but
  it would hide any later failure.
- *Ruled out as the direct cause — `noInterrupts()` around SD calls.* SdFat 2.2.2 on
  SAMD uses the Arduino SPI library with polled transfers (no DMA, no interrupts),
  so SPI works with interrupts off. It does freeze `millis()` (SysTick), which
  SdFat's `Timeout` uses, so a busy card makes the MCU spin instead of returning a
  timeout error. That can hang the node but can't produce a silent "success". The
  node kept running, so no such hang happened. Kept as a latent hazard.
- *Unlikely — RFM95 interrupt during SD traffic.* `RH_RF95::init()` calls
  `spiUsingInterrupt()`, so the SAMD SPI library masks the radio's EIC line inside
  every SPI transaction, including SdFat's. `log_data()` runs after
  `recvfromAck()` has sent the ACK and waited for TX done, with the radio idle.
- *Unlikely — chip-select contention at idle.* `setup()` drives RFM95 CS (8) and
  SD CS (10) high before any SPI traffic; `tft_setup()` configures TFT CS (6)
  before the SD card starts. Each driver brackets its traffic with SPI transactions.
  Not checked: whether the breadboard wiring has a third device (e.g. the TFT
  breakout's own microSD socket) with a floating CS.
- *Open — hypotheses the hardware check decides between:*
  - **H1, silent write failure:** `open()` succeeds every time but `close()`
    fails (or `println()` sets the write error). Something differs between the
    boot-time header write and later writes; the main candidates are the
    `rf95_manager.init()` call that runs after `write_header()` (it calls
    `SPI.begin()` again) and breadboard power/contact on the card (ESD events are
    known on this board).
  - **H2, logging off since the run's boot:** the card failed to start at the
    run's boot (`sd_card_status` false, LED latched), so every write was skipped
    silently, and the one header is from an earlier boot. Needs the card to have
    held that header from before the run (the file is only ever appended).
  - Deciding check: reset the main node with serial captured; record
    `Initializing SD card... OK` or the error, note LED 13, wait for 2-3 readings,
    then pull the card. Header + readings → intermittent (H2 or a later-onset H1).
    Header only, `OK` banner, no `Failed` line → H1, reproducible; a diagnostic
    build that prints `close()`'s result and `sd.card()->errorCode()` names the
    failing step.
- *Bench check result (2026-11-29, user):* fresh file, reset with serial captured.
  Banner: `Initializing SD card... OK`, `Starting receiver... OK`. LED 13 did not
  stay lit. After one reading the file held only the header. **H2 is ruled out and
  H1 is confirmed and reproducible on the first reading after boot.** LED 13 off
  means `sd_card_error` was never set, so neither failure path in `log_data()` ran:
  `file.open()` succeeded and the reading was lost in `println()` or `close()`,
  silently. Also ruled out: SdFat holding the card selected between operations
  (`sd.begin(cs, sck)` uses `SHARED_SPI`, `SdFat.h:73-74`).
  Still open: which step fails and why. The header write is the first write to a
  new file (fresh cluster, no read needed); the first `log_data()` is the first
  append, which must read the partly-filled data sector before writing it, and it
  is also the first SD access after `rf95_manager.init()` and radio traffic. The
  plan's Phase 0 step 5 diagnostic build separates these two.
- *Diagnostic build result (2026-11-30, plan Phase 0 steps 5a+5b):*
  - Before radio init, the setup append test **worked**: `println` 21 bytes, file
    error 0, `close` ok, size on card 210, and the line is on the card. So
    appending (including the read of the partly-filled sector) works.
  - After radio init, for a time request and then a data message: `open` ok,
    **`println` 0 bytes, file error 0x01 (read error)**, `close` ok, size
    unchanged at 210. SdFat card error 0x0C = `SD_CARD_ERROR_CMD18` (SdFat 2.3.1
    reads even a single sector with CMD18 when `ENABLE_DEDICATED_SPI` is on, as it
    is by default, even in shared-SPI mode), with the card's R1 response 0x24 (address
    error + illegal command), then 0x09 (idle + command CRC error).
  - **Mechanism of the silent loss (established):** the first card access after
    the radio starts is the read of the file's last sector before appending. The
    card rejects the read command, so `println()` writes nothing and sets the
    read-error flag. No sector is dirty, so `close()` succeeds. `log_data()`
    checks neither result, so it reports nothing and doesn't latch the LED.
  - **Underlying cause (open, narrowed):** R1 values with illegal-command, CRC
    and idle bits mean the card received corrupted or foreign command bytes. A
    card that lost power would be back in SD-bus mode and not answer in SPI mode
    at all. The leading explanation is that the card sees the radio's SPI
    traffic: its CS is low or floating at the socket instead of following pin 10
    (wiring or breakout), or the shared bus is otherwise disturbed while the
    radio is active. Next checks: plan Phase 0 steps 5c/5d and a meter check of
    the card's CS line.
  - *5c'/5d result (2026-11-30):* the append test right after radio init, before
    any packet was received or sent, **failed**: `println` 0 bytes, file read
    error, card error 0x19 (`READ_TOKEN`), with the card sending 0x00 where the
    data-start token 0xFE belongs, so the card accepted the read command and then
    returned garbage. The test before radio init worked again. With `sd.begin()`
    before every later write (5d), the time-request and data-message lines were
    both written (sizes 105 → 123 → 168 on the card).
  - So **`rf95_manager.init()` alone (no RX/TX yet) leaves the card unable to
    read**, and re-initializing the card recovers it. The SAMD core's
    `SPI.beginTransaction()` reconfigures the SERCOM fully on every
    transaction (`config(settings)`), so the radio's `SPI.begin()` can't leave
    SdFat running with the wrong mode or clock. What remains is the card
    reacting to the radio's init: most likely the radio's register traffic
    reaching the card because the card's CS isn't held high at the socket, or
    the RFM95 reset pulse (pin 4) disturbing it. Not yet known: whether later
    RX/TX traffic also upsets a card that was re-initialized once after radio
    init (plan step 5e).
  - *Hardware check (2026-11-30, user):* continuity from Feather pin 10 to the
    breakout's CS is good, and CS reads 3.3 V at the card with the node idle.
    The card is on an Adafruit microSD breakout, which the user believes pulls
    CS high (from memory, not checked). This makes a broken or floating CS
    unlikely. A static meter reading can't show a short dip while the radio is
    active, so CS isn't fully ruled out; the RFM95 reset pulse and supply
    disturbance during radio init move up the list.
  - *5e result (2026-11-30):* one `sd.begin()` after radio init made the next
    append work (line on the card, size 378 → 428). Then the first write after
    a packet was received and acknowledged failed again: `println` 0 bytes, read
    error, card error 0x0C (CMD18) with R1 0x09 (idle + command CRC error), and
    the same for the following data message. **So ongoing radio activity (RX,
    the ISR's register reads, the ACK transmit) upsets the card too, not just
    radio init.** Moving SD start-up after radio init is not a fix. A
    re-init before each write (5d) is a working stopgap.
  - What the card's replies say: the idle bit means the card went back to its
    post-reset idle state. A card that lost power comes back in SD-bus mode
    and doesn't answer SPI commands at all (SdFat would read 0xFF), so this
    isn't a brownout; it fits the card receiving a reset (CMD0-like) frame,
    i.e. taking part in the radio's SPI traffic. Radio SPI already runs at
    RadioHead's default 1 MHz, so fast-edge signal integrity is unlikely. The
    leading explanation is that the card's CS is pulled low while the radio is
    selected. With pin 10 confirmed connected and high at idle, the next
    suspect is a bridge between the card's CS and the radio's CS (pin 8),
    e.g. a shared breadboard row: both read 3.3 V at idle, so a static check
    wouldn't show it.
  - *Meter check 2 (2026-11-30, user):* no continuity between pin 10 / the
    card's CS and any other pin, including all the RFM95's pins on the board.
    A static bridge between the two chip-selects is ruled out. Still open:
    whether the radio's SPI traffic itself or the radio's power/mode changes
    upset the card (plan step 5g).
  - *5g result (2026-11-30):* before any radio reset or RadioHead init, 20
    hand-made SPI reads of the RFM95 version register (pin 8 as CS, 1 MHz,
    mode 0; read back 0x12, so they reached the radio) were enough to make the
    next append fail the same way (CMD18, R1 0x09). **Any SPI traffic on the
    shared bus addressed to another device upsets the card, even though the
    card's CS is driven high.** Radio power, reset and mode changes are not
    needed. Software looks correct: SdFat runs the card in shared mode
    (`SdFat.h:72-74`) and `spiStop()` drives CS high and sends one 0xFF so the
    card releases MISO (`SdSpiCard.cpp:592-600`); the hand-made 5g transaction
    holds the card's CS high throughout.
  - **Conclusion so far:** the root cause is at the hardware/bus level: the card
    behaves as if selected while another device uses the bus. Candidates: the
    card itself (some cards misbehave if clocked while deselected), the
    breakout (CS buffer/pull-up, or its supply when fed 3.3 V), or a CS dip
    during bus activity from ground bounce or crosstalk on the breadboard (a
    static meter reading can't show it). The firmware's part is that
    `log_data()` never notices the failed read, so every reading is lost
    silently.
  - *Card swap (2026-11-30):* same 5g build, different SD card (failing card: Swissbit
    2 GB microSD; replacement: SanDisk Ultra 16 GB). Every append worked: after the 20 radio reads, after
    radio init with no re-init, and for a data message, a time request (with
    its ACK transmit) and another data message (sizes 105 → 148 → 186 → 236 →
    284 → 302 → 347). **The fault follows the card.**
  - **Root cause:** the original SD card doesn't ignore the bus while
    deselected. SPI traffic to the RFM95 on the shared bus (with the card's CS
    high) puts it into a confused or reset state, so the next sector read
    fails. Because the first `log_data()` after boot is always preceded by
    radio traffic (radio init, then RX and the ACK), every reading in the
    29 h run was lost; the header survived only because it is written before
    the radio starts. `log_data()` then hid the failure: it ignores the result
    of `println()` (0 bytes, read error) and `close()` ("ok", since nothing was
    dirty), so no message was printed and the fault LED stayed off (FR-010,
    FR-011 not met in practice). The breakout and wiring are not at fault as
    far as tested (CS continuity, no bridges, works with another card).
  - Library note: this diagnostic build resolved `greiman/SdFat@^2.1.2` to 2.3.1
    (fresh worktree); the main checkout's build uses 2.2.2. The symptom is the
    same on both. The dependency is not pinned to an exact version, as CLAUDE.md
    requires.

---

<!-- Add new bugs via /fix-bug, or by hand — keep the section format: metadata lines,
     then Reproduction / Expected / Actual / Root Cause. A bug with no reproduction
     steps yet is a symptom report, not a bug entry — get concrete steps before
     assigning an ID if at all possible. -->

---

## BUG-003 — `zeroUSB` firmware build fails: `va_start` not declared in `src/print.cc`

**Severity:** TBD
**Status:** Open
**Reported:** 2026-12-02
**Related requirements:** NFR-008 (Could, Proposed) — firmware builds on the
RocketScream Mini Ultra Pro, which is what the `zeroUSB` / `debugZeroUSB` envs
target. IC-001 — RocketScream isn't a maintained target today, so this doesn't
affect the deployed Feather M0 build.
**Fix plan:** TBD

**Reproduction steps:**
1. On `main` (unpinned `platformio.ini`) or on `jhrg/pin-lib-deps` (TASK-010,
   `atmelsam@8.1.0`), with `lib/soil_sensor_common` checked out.
2. Run `pio run -e zeroUSB`.

**Expected behavior:** The `zeroUSB` environment builds, as `adafruit_feather_m0`
does from the same sources.

**Actual behavior:** Compilation stops in `src/print.cc`:
`error: 'va_start' was not declared in this scope` (lines 27 and 40) and the same
for `va_end` (lines 29 and 43). `[FAILED]`. Seen 2026-12-01 while verifying
TASK-010; the failure is the same with and without TASK-010's pins, so they didn't
cause it. `debugZeroUSB` uses the same board and sources and wasn't built.

**Root cause:** TBD — not investigated. Observation only: `src/print.cc` includes
just `<Arduino.h>` and no `<stdarg.h>` / `<cstdarg>`; the `zeroUSB` board builds
against `framework-arduino-samd` while the Feather uses
`framework-arduino-samd-adafruit`, so the Adafruit core may pull in `<stdarg.h>`
indirectly where the stock core doesn't. Unconfirmed.

---

## BUG-004 — `hast-reader` credential can't read the readings bucket

**Severity:** Medium
**Status:** Fix Planned
**Reported:** 2026-12-27
**Related requirements:** NFR-012 (readers can only read): the read-only path
can't be used or verified. UC-003 (downstream software reads uploaded readings)
precondition: "the consumer holds a read-only credential".
**Fix plan:** `ai-plans/bugfix-reader-credential-plan.md`
**GitHub:** jgallagher59701/HAST_lora_main#16

**Reproduction steps:**
1. On the dev Mac, set `AWS_PROFILE=hast-reader` and `HAST_BUCKET` to the readings
   bucket.
2. Run `.venv/bin/hast-read --output all.csv` (or
   `cloud/scripts/check-reader-access.sh`).
3. Run `aws sts get-caller-identity --profile hast-reader`.

**Expected behavior:** The profile authenticates as the `hast-reader` IAM user in the
bucket's AWS account, and `hast-read` downloads the readings with read-only access.

**Actual behavior:** `hast-read` can't read the bucket with this profile. During
FEAT-001 verification (2026-12-27), the user had to use another AWS user, so the
read-only path is unverified. Step 3 shows that the profile authenticates as IAM user
`jhrg` in a *different* AWS account (ending …4135), not the bucket's account (ending
…1417).

**Root cause:** Local configuration, not repo code or IAM. The `[hast-reader]` profile
in `~/.aws/credentials` holds access key …ATGB. That key belongs to an IAM user in
another AWS account. In the bucket's account, user `hast-reader` exists (created
2026-11-28) with inline policy `hast-read-only` and one active key, …SZKQ, which isn't
the key in the profile. The S3 ingest plan recorded `hast-read` working with this
profile on 2026-11-28, so the profile was overwritten later; when and how is unknown.
Contributing gap in the repo: `cloud/scripts/check-reader-access.sh` never checks
which identity it runs as, so a wrong profile gives misleading list/get failures
instead of "wrong user".
