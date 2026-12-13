# ADR-011 — Insert-only alert outbox, write-ahead delivery, at-least-once with channel-side dedupe, inbox first

- **Status:** Proposed 2026-12-13 (Tech Lead synthesis of R11 on top of R05). Awaiting owner acceptance; **no external channel is chosen or configured**.
- **Related:** [R11](../../research/findings/R11_findings.md), [prototype](../../research/notes/R11_evidence/outbox_proto.py) (15 checks, synthetic data, fake transport), [R05](../../research/findings/R05_findings.md), [ADR-004](ADR-004-storage-and-run-model.md), [ADR-005](ADR-005-packaging-secrets-scheduling.md).

## Decision

1. **Events are created inside the analysis run's transaction** from a transition table; the delivery loop only reads them.
2. **Event key** = `kind | security | context | from>to | session_date | v<data vintage>`; **never wall-clock time**. The vintage is required so a flip-flop inside one session via late corrections is not swallowed (mutation-tested).
3. **Transition table (R11 §4.2):** a holding entering `EXIT_REVIEW`, `TAKE_PROFIT_REVIEW` or `INVALIDATED` is HIGH and is never suppressed by acknowledgement or by zero sellable quantity; a holding entering `INSUFFICIENT_DATA` is MEDIUM; a new `ENTRY_SETUP` is MEDIUM, capped at 3 per run (rest digest-only); `ENTRY_SETUP → WEAKENING` MEDIUM; `→ INVALIDATED/EXPIRED` INFO; everything else digest-only. The digest repeats the latest state and exists even when nothing qualifies (A25).
4. **Delivery is an append-only write-ahead log** per `(event, channel)`: `started` before every send, then `sent` (transport acknowledgement and message id), `failed` (with `retry_after`) or `abandoned`; state is derived by a view. `delivered_at` is the acknowledgement time only (A27).
5. **Retry:** "not before" times (+5 min, +30 min, +2 h, +6 h), evaluated at every trigger (scheduled run, logon, resume, app launch); cap 5 attempts, then `abandoned` and a banner. Three consecutive authentication-type failures stop retries on that channel (`CHANNEL_AUTH_REQUIRED`).
6. **Guarantee:** at-least-once delivery; exactly-once *effect* only where the channel dedupes by token. A crash between send and acknowledgement may produce one re-send with the same token, labelled where the channel cannot dedupe. This is why A22's wording should change (synthesis §5).
7. **Structural guards:** a database trigger blocks any external delivery of a synthetic event; a new-setup event past its `deliver_by` is abandoned (`EXPIRED_BEFORE_DELIVERY`), a late holding warning is still sent and labelled late; HIGH is dispatched first.
8. **Operational alerts:** push externally only what changes what the user can trust or do (`VNSTOCK_AUTH_REQUIRED` once per session; persistent provider failure past the cutoff once); partial coverage, missed run, abandoned delivery, stale backup and unconfirmed calendar are banner and digest footer only.
9. **Channels:** local inbox and digest first. Shortlist to offer the user, none configured: **email (Gmail app password)**, **Zalo Bot** (pricing, quota and whether the user must message first are Unknown; Terms §VIII.2 bars using output for financial decisions "without lawful professional competence", a conditional clause re-read on the page, 20/4/2026), **Telegram** (only after a test on the user's ISP; Vietnam ordered it blocked in 2025). Toast is an optional local extra.

## Consequences

- R05's schema gets additive columns (`event_type, security_id, from_state, to_state, session_date, vintage_seq, deliver_by`; delivery `started`, `retry_after`, `transport_msg_id`); P0 completes the DDL.
- Not prototyped: the channel circuit breaker, `restore_epoch` suppression, concurrency between batch and UI, a real transport, clock changes, Task Scheduler.
- Product choice open: should a withdrawn, already-alerted setup (`ENTRY_SETUP → WAIT` on a correction) send an INFO event? Default here: digest only.
- Runner-up: one mutable outbox row per event and channel. Simpler to query but breaks R05's insert-only rule and the attempt history.
