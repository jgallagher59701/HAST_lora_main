<!-- CONTRACT: one entry per ACCEPTED feature — a unit of new capability that groups
     the FR/NFR/UC IDs it delivers and the plan that builds it. Proposed features
     (ideas not yet accepted) do NOT live here; they live wherever this project
     collects ideas (see "Issue tracker" in .claude/rules/project.md), and an
     entry's Origin field points back to one. The optional GitHub field
     (owner/repo#N) links the entry to a GitHub issue; the log stays the source of
     truth. A FEAT is not a requirement: it never states behavior itself, it
     cites the FR/NFR/UC rows that do. Delete the FEAT-EXAMPLE section once you've
     seen the shape. -->

# Feature Log

Convention: `FEAT-###`, sequential, never renumbered. Status: `Planned` →
`In Progress` → `Done` (or `Won't Do` / `Superseded by FEAT-0XX`). Change status
with `/features FEAT-### <status>`, not by hand, so the Status history line gets
written and, on `Done`, the cited FRs are set to `Implemented`. **Only the user sets
`Done`.** It's a claim about verified, shipped work, not something to infer from a
plan's phases being finished.

Whether a plan exists is shown by the `Plan:` field (`None yet` or a path), not by
the status. A feature's status is its lifecycle; a plan's own `Status` describes only
the plan document.

---

## FEAT-EXAMPLE — Password reset by email

*(delete this section once you've seen the shape)*

**Status:** In Progress
**Created:** YYYY-MM-DD
**Requirements:** FR-EXAMPLE, UC-EXAMPLE
**Constraints:** None found
**Plan:** `ai-plans/password-reset-plan.md`
**Origin:** https://github.com/OWNER/REPO/issues/42
**GitHub:** OWNER/REPO#42

**Summary:** Users who forget their password can reset it through a time-limited
link sent to their registered email address.

**Status history:**
- YYYY-MM-DD — logged as `Planned`
- YYYY-MM-DD — `Planned` → `In Progress`

---

## FEAT-001 — CSV download of uploaded readings

**Status:** Done
**Created:** 2026-12-26
**Requirements:** FR-018, UC-003, NFR-012
**Constraints:** IC-010 — the issue suggested AWS Athena, an AWS-only query service;
dropped during planning (2026-12-26). `hast-read` uses only the provider-neutral
`ObjectStore`, and boto3 stays in the S3 adapter
**Plan:** `ai-plans/csv-download-plan.md`
**Origin:** https://github.com/jgallagher59701/HAST_lora_main/issues/12
**GitHub:** jgallagher59701/HAST_lora_main#12

**Summary:** A host-side Python tool downloads readings stored in the cloud object
store as CSV, from a bucket named by an optional argument (defaulting to the
uploader's bucket), optionally limited to one site and, within a site, to included
or excluded node numbers. Note: CSV output and node exclusion aren't stated by any
FR; they're treated as details of FR-018 / UC-003.

**Status history:**
- 2026-12-26 — logged as `Planned`
- 2026-12-26 — `Planned` → `In Progress`
- 2026-12-27 — `In Progress` → `Done`

---

<!-- Add new features via /new-feature, and change status via /features — keep the
     section format: metadata lines, then Summary, then Status history (append-only,
     oldest first). Requirements must list real FR/NFR/UC IDs; a feature with none
     isn't ready to log — add them with /new-requirement first. -->
