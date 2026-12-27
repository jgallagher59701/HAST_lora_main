<!-- CONTRACT: WHY things are the way they are. Never a log of what happened (that's
     git history / ai-plans/) — only calls that could plausibly have gone another way,
     with the reasoning captured so it isn't re-litigated from scratch in six months. -->

# Decisions

Convention: `ADR-###`, sequential, never renumbered. A superseded decision stays in
the file with `Status: Superseded by ADR-0XX` — the reasoning that led somewhere wrong
is often as useful later as the reasoning that led somewhere right.

---

## ADR-EXAMPLE — Use a time-limited link, not a one-time code, for password reset

*(delete this section once you've seen the shape)*

**Date:** YYYY-MM-DD
**Status:** Accepted

**Context:** Password reset needed a mechanism that works from any device, including
one the user isn't currently signed in on.

**Decision:** Emailed link with a signed, expiring token, rather than a numeric code
entered back into the original device.

**Alternatives considered:**
- Numeric code — simpler to implement, but assumes the user is on the same device
  they requested from, which broke for a chunk of support tickets historically.

**Consequences:** Reset flow now depends on transactional email deliverability, which
becomes a new failure mode to monitor (see IC-EXAMPLE if a related constraint exists).

**Related:** FR-EXAMPLE, UC-EXAMPLE

---

## ADR-001 — Readings reach the cloud store through a provider-neutral HTTPS ingest contract

**Date:** 2026-11-26
**Status:** Accepted

**Context:** FR-017 requires every reading to reach a cloud object store, and
IC-010 forbids depending on one provider outside a replaceable adapter. The
proof of concept forwards readings from a host on USB serial; later uplinks
(an LTE Notecard via a Notehub route, a satellite modem's webhook) will be
different senders. Whatever sits in front of the store must be callable by all
of them without each sender holding cloud-provider credentials.

**Decision:** Senders deliver readings by HTTPS POST of one JSON record to an
ingest endpoint. The endpoint validates the record and writes it to the store
through a storage adapter.

- **Request:** `POST <endpoint>`, `Content-Type: application/json`, header
  `X-HAST-Token: <shared secret>`, body = one record (schema below).
- **Responses:**
  - `201` stored.
  - `200` already stored. A duplicate is success, not an error (NFR-013).
  - `400` invalid record; the body is `{"error": "<reason>"}`. The sender must
    not retry it.
  - `401` missing or wrong token.
  - `5xx` or no response: the sender retries later.
- **Record schema, version 1:**

  | Field | Type | Meaning |
  |---|---|---|
  | `schema` | integer | Always `1` for this version |
  | `site` | string, `[A-Za-z0-9_-]{1,32}` | Main node's site identifier |
  | `node` | integer 1–15 | Leaf node address (IC-005) |
  | `message` | integer 0–4294967295 | Leaf's message number; restarts when the leaf resets |
  | `time` | integer 0–4294967295 | Reading time, UTC epoch seconds, from network time |
  | `battery_v` | number | Battery voltage, V |
  | `last_tx_duration_ms` | integer | Leaf's previous transmit duration, ms |
  | `temp_c` | number | Temperature, °C |
  | `humidity_pct` | number | Relative humidity, % |
  | `status` | integer 0–255 | Sensor status code |
  | `received_at` | string, `YYYY-MM-DDTHH:MM:SSZ` | When the forwarder received the reading, UTC |

- Senders hold only the endpoint URL and the shared secret, never
  cloud-provider credentials.

**Alternatives considered:**
- The host writes straight to the object store with provider credentials.
  This is simpler for the proof of concept, but it tests a path no field
  uplink will use, and it puts write credentials on every sender.
- Provider IoT services such as AWS IoT Core with per-device certificates.
  Heavier to set up, provider-specific, and Notehub and satellite services
  deliver by HTTPS webhook anyway.

**Consequences:** One small function sits between senders and the store and
must be deployed per provider. The shared secret is the only sender
credential; leaking it allows adding records but not reading or deleting
them (NFR-012). A schema change needs a new `schema` version, not an edit to
version 1.

**Related:** FR-017, NFR-012, NFR-013, UC-003, IC-010

---

## ADR-002 — One immutable object per reading, named by site, date, node, time and message; AWS S3 first

**Date:** 2026-11-26
**Status:** Accepted

**Context:** FR-018 requires selecting stored readings by site, date and node
without reading every record. NFR-013 requires exactly one record per
(node, time, message) however often a reading is re-sent. IC-010 limits the
store to features every web object store offers. Leaf message numbers restart
on reset, and leaves always request a time sync before sending a reading
(UC-002), so `time` is network time.

**Decision:**
- Each reading is stored as one object, never modified, at
  `readings/site=<site>/date=<YYYY-MM-DD>/node=<NN>/<TTTTTTTTTT>-<message>.json`, where:
  - `date` is the UTC date of the record's `time`.
  - `NN` is the node number zero-padded to 2 digits.
  - `TTTTTTTTTT` is `time` zero-padded to 10 digits, so keys sort by time.
- The object body is the record as JSON with sorted keys, `Content-Type:
  application/json`.
- Objects are created with a conditional "create only if absent" write. If the
  key already exists, the write is reported as already stored and nothing
  changes. This gives NFR-013 and the "writer can only add" part of NFR-012
  without granting overwrite or delete.
- The `key=value` path segments let query tools (DuckDB, Athena, pyarrow) treat
  site, date and node as columns.
- The first provider is AWS S3, using `PutObject` with `If-None-Match: *`.
  Google Cloud Storage (`ifGenerationMatch=0`) and Azure Blob Storage
  (`If-None-Match: *`) offer the same primitive, so the layout moves unchanged.

**Alternatives considered:**
- Appending readings to daily files. Object stores can't append, so every
  reading would rewrite the file, and concurrent writers would lose data.
- Keying by (node, message) only, the original NFR-011. Message numbers
  restart when a leaf resets, so a new reading would collide with an old one
  and be dropped.
- Partitioning by the forwarder's receive time. Robust to bad leaf clocks, but
  files readings by when they arrived rather than when they were taken, which
  matters after an outage.

**Consequences:**
- Many small objects (one per reading). That's fine at 15 nodes; a later
  merge job or a stream batcher can reduce the count if readers need it.
- Correct dates depend on the main node's RTC holding UTC. Separate
  time-setter work makes it so; until then, dates may be offset.

**Related:** FR-017, FR-018, NFR-012, NFR-013, UC-003, IC-002, IC-010

---
