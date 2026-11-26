# HAST Main Node: Remote Data Uplink Options

Nov 26, 2026 · @James

## Summary

Recommendation: add a Blues Notecard Cellular (NOTE-NBNAN, LTE-M) on a Notecarrier-F under the existing Feather M0, and route its data from Notehub to AWS. This keeps IC-001 intact and works in both the field and the lab.

The goal is to forward every reading the main node receives to a remote system, for example an AWS S3 bucket. Nothing in the requirement docs covers this yet, so the requirements and decisions listed under Open issues must be written before any implementation plan.

Whatever transport is chosen, the design is the same: a co-processor does the networking, the SD card stays the system of record, and the SAMD21 never blocks on the network.

## Current system

The main node is an Adafruit Feather M0 (SAMD21) that listens on LoRa, logs each reading to its SD card, prints it to USB serial and shows it on a TFT display. Today the only way data leaves the node is the SD card or a PC running `PyNodeLog.py` on the USB serial line (FR-015).

| Resource | Pins / bus | Notes |
| --- | --- | --- |
| RFM95 LoRa radio | SPI, CS D8, IRQ D3, RST D4 | Must listen continuously today (FR-001, IC-009) |
| SD card | SPI, CS D10 | System of record (FR-002, FR-011) |
| TFT display | SPI, CS D6, DC D5 | ST7735/ST7789 driver (IC-006) |
| DS3231 RTC | I2C, address 0x68 | Network time source (FR-006, IC-002) |
| Free for an uplink | `Serial1` on D0/D1, I2C bus | Plus a spare GPIO to power-gate a co-processor |

Relevant constraints: IC-001 (Feather M0 is the only supported target), IC-006 (fixed hardware libraries), and FR-016 / NFR-007 (battery-powered, duty-cycled main node; both still Proposed).

## Architecture common to all options

&#91;embedded content: uplink architecture · main node, co-processor, cloud\]

The SAMD21 writes each reading to SD first, hands it to the co-processor, and goes straight back to listening on LoRa; acks arrive later. Only the transport inside the co-processor box changes between options.

- **Framing:** each record carries a sequence number and checksum, and the co-processor acks by sequence number.
- **Store-and-forward:** the SAMD21 keeps the last acked sequence number on SD and replays from there after an outage, so nothing is lost or sent twice.
- **Uplink interface:** a transport-agnostic interface in `lib/` (send a record, take an ack, track the cursor), plain C++ with native unit tests, so WiFi and LTE can both sit behind it.

## Cloud side

Don't have the device PUT directly to S3. A direct PUT needs AWS SigV4 request signing, a clock within 15 minutes of UTC, and long-lived IAM secret keys stored on a field device. Use a service in between instead.

| Path | How the device authenticates | Trade-off |
| --- | --- | --- |
| Notehub route to AWS | Notecard identity, handled by Blues | Simplest if using a Notecard; adds a vendor dependency |
| API Gateway + Lambda to S3 | HTTPS POST with an API key header | Keys rotate without reflashing; object layout changes on the server |
| AWS IoT Core (MQTT/TLS) + IoT rule to S3 | Per-device X.509 certificate | AWS's intended device path; tight on ESP8266 memory |
| Non-AWS HTTPS endpoint | Whatever that server requires | Worth considering if data ends up on an OPeNDAP server anyway |
| Direct S3 PUT | SigV4 with IAM keys on the device | Not recommended |

S3 objects can't be appended to. Write one object per reading or per batch, keyed like `hast/<site>/<node>/YYYY/MM/DD/<timestamp>.json`; Athena can query that layout. At 15 nodes the per-request cost is negligible.

Time: confirm whether the DS3231 holds UTC or local time. FR-007 sets it to the firmware's build time, which is probably local. TLS certificate checks need a correct clock; the cellular network or NTP can supply UTC.

## WiFi option

WiFi works where a site has a network, which is true in the lab but uncertain in the field. If WiFi is used, the ESP-01 (ESP8266) is the best fit, but only running its own firmware as a smart bridge.

| Option | What it is | Fit |
| --- | --- | --- |
| ESP-01 with custom firmware | ESP8266 on `Serial1`, written on the Arduino ESP8266 core | Keeps IC-001; ESP handles WiFi, TLS (BearSSL) and retries |
| ESP-01 with stock AT firmware | SAMD21 drives the modem with AT commands | Rejected: the SAMD21 blocks 1 to 3 s per HTTPS request and misses LoRa packets (FR-001) |
| ESP32 as the main MCU | Replace the SAMD21; RadioHead, SdFat and RTClib run on it | Most capable, but supersedes IC-001 |
| PyPortal Titano | SAMD51 main MCU plus an ESP32 WiFi co-processor | Closer port, but its display driver differs (IC-006) and LoRa must be added |

ESP-01 hardware notes:

- Current peaks of 300 to 400 mA; the Feather's 600 mA 3.3 V regulator is marginal, so add 100 µF or more of bulk capacitance or a separate regulator.
- Pull CH\_PD/EN high, or wire it to a SAMD GPIO to power-gate the module.
- 1 MB flash (512 KB on some modules) and about 40 KB of heap, enough for one TLS connection.
- Programming needs a USB-serial adapter with GPIO0 held low.

## LTE-M option

LTE-M (Cat-M1) is the preferred transport: it works at most field sites and in the lab. All three major US carriers support it, its 300 kbps to 1 Mbps is plenty, and its power-saving modes (PSM/eDRX) help with FR-016. NB-IoT coverage in the US is patchier, and 2G/3G networks are shut down, so older modules such as the Adafruit FONA 800/808 won't connect.

There are two ways to build it:

- **Blues Notecard (recommended).** The SAMD21 sends small JSON notes over I2C. The Notecard queues them in its own flash, handles TLS and device identity, and uploads on a schedule; Notehub routes the data to AWS. Cellular, WiFi and combined variants share one API.
- **Raw LTE-M modem with AT commands.** Full control and any SIM provider (Hologram, Soracom, 1NCE, a carrier IoT plan). The SAMD21 must run a non-blocking AT-command state machine covering network attach, TLS with certificates loaded on the module, and HTTP. This is a lot of fiddly code, and the AWS authentication problem remains.

Planning notes:

- **Power:** transmit bursts reach 0.5 to 2 A, so a LiPo or large capacitor is needed. In PSM the modem sleeps at microamps. Batched uploads, for example hourly, make battery operation workable.
- **Data budget (illustrative; the real reporting interval is TBD):** 15 nodes reporting every 15 minutes at about 100 bytes is about 150 KB/day of payload. Per-reading TLS overhead could multiply that 3 to 5 times; batching keeps it to a few MB a month.
- **Antenna and certification:** use a carrier-certified module with its approved antenna, and plan antenna placement on the enclosure.

## LTE-M hardware sources

The Notecard on a Notecarrier-F is the only option that keeps IC-001 without a raw-modem driver to write. Prices and availability were checked by web search in November 2026 and should be confirmed before ordering.

| Source | Keeps IC-001? | What it is | Caveats |
| --- | --- | --- | --- |
| [Blues Notecard NOTE-NBNAN](https://dev.blues.io/datasheets/notecard-datasheet/note-nbnan) on [Notecarrier-F](https://blues.com/products/notecarrier/notecarrier-f/) | Yes | Quectel BG95-M1 LTE-M modem covering the US, Canada and Mexico, 500 MB of data included; Feather-compatible carrier | The $99 Cell+WiFi Feather kit is LTE Cat-1 bis, not LTE-M; order the NBNAN SKU. Launch price was about $49; current price and Notehub terms unconfirmed |
| [Botletics SIM7000 shield](https://hackster.io/products/buy/25740) | Yes | SIM7000 LTE-M/NB-IoT plus GPS, Uno-format shield, from about $40; [Arduino library](https://www.github.com/botletics/Botletics-SIM7000) | Raw-modem route; not Feather-shaped, so wire it to `Serial1` and check logic levels |
| [Waveshare SIM7080G HAT](https://waveshare.com/wiki/SIM7080G_Cat-M/NB-IoT_HAT) | Yes | Newer SIMCom LTE-M/NB-IoT module; Raspberry Pi HAT with UART pins broken out | Raw-modem route; SIM slot accepts only 1.8 V SIMs |
| [SparkFun SARA-R5 breakout](https://www.sparkfun.com/products/18031) | Yes | u-blox SARA-R5 LTE-M with a good [Arduino library](https://github.com/sparkfun/sparkfun_u-blox_sara-r5_arduino_library) | Retired; only if old stock turns up |
| [Arduino MKR NB 1500](https://docs.arduino.cc/hardware/mkr-nb-1500) | No (different board, same SAMD21) | SAMD21 plus a u-blox SARA-R410M modem on one board | Sold out at major stores; Particle has [deprecated the R410M](https://docs.particle.io/reference/discontinued/cellular/r410-modem-deprecation/). Could be added as a second target, like NFR-008 |
| [Particle Boron 404X](https://developer.particle.io/boron) | No | nRF52840 with LTE-M in a Feather footprint | Full MCU and toolchain port, tied to Particle's cloud |

## Open issues and requirements gaps

No requirement covers remote data forwarding yet; FR-015 (the PC logging script) is the closest. These need to be written and decided before an implementation plan:

- [ ] New FR: the main node forwards each received reading to a remote endpoint.
- [ ] New NFR: delivery guarantee and latency, for example no data lost across an outage of up to N hours (N is TBD).
- [ ] New NFR: monthly data volume or cost ceiling for the cellular plan (TBD).
- [ ] New IC or ADR: the transport (LTE-M, US bands), Notecard vs. raw modem, the cloud path and how the device authenticates.
- [ ] ADR: co-processor bridge rather than an MCU swap, which keeps IC-001.
- [ ] Decide how uplink power fits FR-016 and NFR-007 (battery-powered, duty-cycled main node, both Proposed).
- [ ] Decide whether the Notecard host library's heap use is acceptable on the SAMD21. I believe `note-arduino` (built on `note-c`) allocates JSON objects per request, which conflicts with the project's rule against dynamic allocation after `setup()`. This hasn't been checked in its source.
- [ ] Confirm whether the DS3231 RTC holds UTC or local time.
- [ ] Confirm the leaf nodes' reporting interval, to size the data budget.
- [ ] Confirm the Notecarrier-F's battery and solar inputs suit FR-016.

NFR-009 (ESP8266 as the main MCU) is a different thing from an ESP-01 co-processor and shouldn't be read as covering this work.

## Next steps

1. Buy one NOTE-NBNAN and a Notecarrier-F, and prototype a single reading going from the Feather M0 to Notehub to S3, off the main branch.
2. Record the transport and cloud-path choice as an ADR, and add the FR and NFRs above with `/new-requirement`.
3. Draft the implementation plan with `/plan-feature`, citing those IDs.

## Sources

- [Blues Notecard product family](https://dev.blues.io/notecard/notecard-product-family/)
- [NOTE-NBNAN datasheet](https://dev.blues.io/datasheets/notecard-datasheet/note-nbnan)
- [Notecarrier-F](https://blues.com/products/notecarrier/notecarrier-f/)
- [Blues Cell+WiFi kits](https://shop.blues.com/products/blues-global-starter-kit)
- [Hackster: Blues launch pricing](https://www.hackster.io/news/blues-wireless-emerges-from-stealth-mode-with-50-lte-modem-bundled-with-10-years-of-prepaid-service-81c8d808165c)
- [Botletics SIM7000 shield kit](https://hackster.io/products/buy/25740)
- [Botletics SIM7000 library](https://www.github.com/botletics/Botletics-SIM7000)
- [Waveshare SIM7080G HAT](https://waveshare.com/wiki/SIM7080G_Cat-M/NB-IoT_HAT)
- [SparkFun SARA-R5 library](https://github.com/sparkfun/sparkfun_u-blox_sara-r5_arduino_library)
- [SparkFun LTE GNSS Breakout (retired)](https://www.sparkfun.com/products/18031)
- [Arduino MKR NB 1500](https://docs.arduino.cc/hardware/mkr-nb-1500)
- [Particle R410 modem deprecation](https://docs.particle.io/reference/discontinued/cellular/r410-modem-deprecation/)
- [Particle Boron](https://developer.particle.io/boron)
