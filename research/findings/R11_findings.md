# R11 Findings — Alert reliability, free notification channels and local scheduling

**Researcher:** research agent (Claude) + 1 web sub-agent (channels) · **Date:** 2026-12-13 · **Effort spent:** about 4 h · **Spec:** [specs/R11_alerts_scheduling.md](../specs/R11_alerts_scheduling.md)

**Scope note.** Builds on [R05 §4.4 and Appendix A](R05_findings.md) (single-writer SQLite, insert-only `alert_event`, append-only `alert_delivery`, derived missed runs). R11 does not redo that; it fills what R05 left open (event key, delivery state machine, retry policy, transition rules, digest, operational alerts, channel menu) and tests it in a throwaway prototype, [R11_evidence/outbox_proto.py](../notes/R11_evidence/outbox_proto.py). R01 (TCBS) was descoped by the owner, so nothing here depends on a TCBS token; `AUTH_REQUIRED` is treated generically.

## 1. Recommendation (read this first)

- **Recommend:** keep R05's insert-only outbox and extend it with five changes, all tested in the prototype (15 checks, one mutation-tested):
  1. **Event key without wall-clock time:** `kind | security | context | from>to | session_date | v<vintage>`; the vintage is needed so a flip-flop inside one session (via late corrections) is not swallowed.
  2. **Generate events inside the analysis run's transaction from a transition table; the delivery loop only reads them.** Replays add nothing (A03).
  3. **Delivery as a write-ahead log:** a `started` row before every send, then `sent`, `failed` (with `retry_after`) or `abandoned`; state is *derived* from the latest row, never updated.
  4. **At-least-once delivery, exactly-once effect only where the channel dedupes by a token.** Pass `event_key` as the token. Where it cannot, a crash between send and acknowledgement yields one labelled duplicate (see §5, proposed A22 wording).
  5. **Structural guards:** a database trigger blocks any external delivery row for a synthetic event; a stale new-setup event is abandoned (`EXPIRED_BEFORE_DELIVERY`) instead of pushed after the next open; a holding warning is never suppressed and is sent first.
  Start with the local inbox and daily digest; offer the user the channel shortlist in §4.3; configure nothing until they choose.
- **Runner-up (outbox):** one mutable `alert_outbox(status, attempts, next_try_at)` table. Simpler to query, but it breaks R05's insert-only rule and loses the attempt history. Choose it only if the derived-state view proves a performance or maintenance problem; at tens of events a day it will not.
- **Confidence:** **Medium-High** for the outbox, transition rules and retry policy (Observed in the prototype with synthetic data and a fake transport; SQLite 3.45.3 here, window functions needed); **Medium** for channels (official documentation read, terms-of-service positions partly Unknown, nothing sent); **Medium-Low** for scheduling, which inherits R05's untested points (Task Scheduler after Modern Standby resume, real data-ready time).
- **Would flip the decision:** a channel API that cannot report a message id or acknowledgement (then `sent` only means "accepted by our side" and the digest must say so); the P6 laptop test showing no trigger fires after resume (then rely on logon and app-launch triggers and make the missed-run banner the primary alarm); a real data-ready time later than the chosen cutoff.
- **Needs user decision / gate:** none of G1–G3. **Needs the user's choice** of an external channel and destination (§16 of the handoff) before P5 wires a transport; the safe default stays "in-app only".

## 2. Answers to the spec's research questions

| # | Question (short) | Answer | Status | Evidence |
| --- | --- | --- | --- | --- |
| Q1 | Outbox pattern, key, retry | R05 tables plus: event columns `event_type, security_id, from_state, to_state, session_date, vintage_seq, deliver_by`; delivery rows `started/sent/failed/abandoned` with `retry_after` and `transport_msg_id`; derived `alert_delivery_state` view; retry schedule +5 min, +30 min, +2 h, +6 h, cap 5 attempts; key as above | Observed (prototype) | [P1] §4.1 |
| Q2 | Meaningful transitions; re-runs; corrections | Transition table (§4.2); event only when the new state differs from the stored latest state; digest always repeats the latest state; replays idempotent by key and by `WHERE NOT EXISTS`; new vintage with the same state creates no event, with a changed state creates a new one | Observed (prototype) | [P1] §4.2 |
| Q3 | Free channels | Shortlist and table in §4.3 | see §4.3 | [S1]-[S9] |
| Q4 | Digest format | Template in §4.4: holdings first, then new setups, then coverage footer; capped, `DEMO`/`SYNTHETIC` banner, no ranking claims beyond the honest score label | Inferred (design) | handoff §10.2, §19.2 Ex. 4 |
| Q5 | Scheduling, missed runs | Poll for data completeness from the per-exchange ready time with a cutoff; catch-up labelled LATE; delivery retries are "not before" times evaluated on every trigger, not timers (§4.5) | Documented (R05) + Inferred | R05 §4.4 |
| Q6 | Operational alerts | Table in §4.6: only conditions that change what the user can trust or do are pushed; the rest is a banner or digest footer | Inferred (design) | handoff §10.3 |

## 3. Options compared

| Option | Free-first gate | Fit to handoff | Effort / complexity | Key risk | Verdict |
| --- | --- | --- | --- | --- | --- |
| A. R05 insert-only outbox + write-ahead delivery rows + derived state (recommended) | Yes | A03, A22, A27 directly; consistent with R05 guards | Small (two tables, one view, three triggers) | Needs SQLite window functions (3.25+; R05 already wants 3.51.3+) | **Recommend** |
| B. One mutable outbox row per event/channel | Yes | A22 yes, but contradicts R05's insert-only rule and the restore-safe design | Smaller query code | Silent overwrite of attempt history; harder to audit | Runner-up |
| C. In-memory queue or send straight after the scan | Yes | Fails §10.3 "persist before delivery" | Smallest | Loses alerts on crash; duplicates on re-run | Rejected |
| D. External queue or broker | Needs a service | Breaks the local-only single-user design | Large | Over-engineering | Rejected |

## 4. Details and evidence

### 4.1 Outbox schema and delivery state machine (Q1)

Changes relative to R05 Appendix A (all additive; R05's file is not edited, see §5):

```sql
-- alert_event: add event_type, security_id, from_state, to_state, session_date,
--              vintage_seq, deliver_by (nullable); keep event_key UNIQUE and the guard triggers.
-- alert_delivery: status IN ('started','sent','failed','abandoned'); add retry_after, transport_msg_id;
--                 PRIMARY KEY (event_key, channel, attempt, status).
-- Guard: BEFORE INSERT ON alert_delivery WHEN channel <> 'inbox' AND the event is synthetic -> ABORT.
-- View alert_delivery_state: latest row per (event_key, channel), ordered by attempt then
--      sent > abandoned > failed > started.
```

The local inbox is the `alert_event` table itself; no delivery rows are needed for it. Delivery rows exist only for external channels.

State diagram (per event and channel):

```text
(no row) --send--> started --transport ack--> sent                      [terminal]
                      |--transport error--> failed(retry_after) --due--> started (attempt+1)
                      |--process crash----> started (no result row) --next trigger--> started (attempt+1, same token)
failed/started --attempt > cap--------------> abandoned(MAX_ATTEMPTS)    [terminal; banner + digest footer]
any non-sent  --deliver_by passed (setups)--> abandoned(EXPIRED_BEFORE_DELIVERY)
holding warnings never expire; they are sent late and labelled late
```

Rules:
- **Event generation is part of the analysis run's transaction.** The delivery loop never creates events. If delivery fails the event already exists (the spec's first trap).
- **`delivered_at` is the transport acknowledgement only** (`sent` row `at` plus `transport_msg_id`). A scheduled time is never copied into it (A27).
- **Retry timing is "not before".** A sleeping laptop has no timers, so every trigger (scheduled run, logon, resume, app launch) calls the same `deliver()` which sends what is due. Backoff: +5 min, +30 min, +2 h, +6 h; cap 5 attempts. These numbers are a design choice (Inferred), not taken from any channel's documentation.
- **Channel circuit breaker (proposed, not prototyped):** three consecutive failures of an authentication kind (revoked token, blocked bot, rejected SMTP login) stop retries on that channel and raise `CHANNEL_AUTH_REQUIRED` in the banner; the events stay in the inbox.
- **Restore safety (from R05):** pass `event_key` as the channel idempotency token, append delivered keys to a plain-text log outside SQLite, and a `restore_epoch` row suppresses external delivery of events created before the restore. Not prototyped here.
- **Exactly-once is not claimable in general.** The prototype shows the crash window: `started` written, message sent, process dies before the `sent` row. Recovery resends with the same token. A channel that honours the token shows one copy; one that does not shows two. Hence the honest guarantee is *at-least-once delivery, exactly-once effect only with channel-side dedupe*.

Prototype results (Observed, synthetic data, fake transport, Python 3.13 venv, SQLite 3.45.3, 2026-12-13): 15 checks pass: replay adds nothing; same state on the next session produces a digest only; flip-flop within one session on new vintages yields a second event; empty scan yields a digest saying "No eligible opportunities today." and no transition; cap of 3 new-setup events with the rest in the digest; retries stop at the cap and the event row survives; crash recovery with and without channel dedupe (1 copy versus 2); synthetic events are never due and a trigger blocks them even if the dispatcher is wrong; catch-up event has real `created_at`, `late=1` and no `sent` row until an acknowledgement; holding warning is dispatched first; stale setup abandoned while the late holding warning is sent. **Mutation test:** removing the vintage from the key makes the flip-flop check fail, so that check is not vacuous. Not tested: concurrency between the batch and UI processes (R05 gives each file one writer), a real transport, clock changes, Task Scheduler.

### 4.2 Transition semantics (Q2)

An event is emitted only when the new state differs from the stored latest state for that `(security, context)`. Contexts are `holding` (a real lot exists) and `watchlist`/`discovery` (ownership never assumed). The digest repeats the latest state regardless.

| Context | Transition (prev → new) | Event | Severity |
| --- | --- | --- | --- |
| holding | any → `EXIT_REVIEW`, `TAKE_PROFIT_REVIEW`, `INVALIDATED` | yes, **never suppressed**, not affected by acknowledgement, or by zero sellable quantity (handoff §10.1) | HIGH |
| holding | any → `INSUFFICIENT_DATA` | yes (cannot evaluate a real holding) | MEDIUM |
| holding | recovery or de-escalation (e.g. `EXIT_REVIEW` → `WAIT`) | no (digest only) | n/a |
| watchlist / discovery | any → `ENTRY_SETUP` (including from none) | yes, capped at 3 per run; excess shown in the digest only | MEDIUM |
| watchlist / discovery | `ENTRY_SETUP` → `WEAKENING` | yes (the user may have prepared an order) | MEDIUM |
| watchlist / discovery | `ENTRY_SETUP` → `INVALIDATED` or `EXPIRED` | yes | INFO |
| watchlist / discovery | everything else (`WAIT`, `INSUFFICIENT_DATA`, de-escalations) | no; `INSUFFICIENT_DATA` appears in the digest coverage footer | n/a |
| any | same state as stored | no | n/a |

Re-runs and corrections:
- **Same session, same data vintage (replay):** the key collides and `WHERE NOT EXISTS` inserts nothing (A03). The stored latest state is also already updated, so no transition is computed.
- **Same session, new vintage, same state:** no transition, no event.
- **Same session, new vintage, state flips and flips back:** each flip that qualifies under the table is a new event because the vintage is in the key. Note the gap: a correction that moves an alerted setup straight back to `WAIT` is **digest only** (§4.2 sends nothing for `ENTRY_SETUP` → `WAIT`), so a user who already saw the setup alert learns of its withdrawal only from the "changes since last digest" section. Whether that deserves an INFO event is a product choice for the PO (Open question).
- **Late data after the next open** (stale setup): not pushed externally (`deliver_by`), still in the inbox with its late label.
- **First run ever:** previous state is none; `NONE → WAIT` is silent, `NONE → ENTRY_SETUP` and a holding in an alarm state alert.
- The digest is one event per `(session, vintage)` even when nothing qualifies (A25: a valid empty result, never a forced top pick).

The thresholds (cap of 3, which transitions are INFO) are product choices, **Inferred**, made to follow Exchange 4 of the handoff ("conditional plans, expiry, deduplication and holding changes take priority over alert quantity"). They belong in config so the user can change them.

### 4.3 Free channels (Q3)

Web research by a sub-agent on 2026-12-13 (official pages read; nothing sent, no account created, no credential handled). **Status tags:** D = Documented (official text says so), O = Observed on a public page, I = Inferred, U = Unknown. **Only the Zalo Bot terms clause was re-read by me against the page (D); every other row is the sub-agent's read and is not independently re-verified.** Limits and prices change; re-check at setup.

| Channel | Cost | Setup | Delivery proof / dedupe | Rate limits | Privacy | Laptop asleep |
| --- | --- | --- | --- | --- | --- | --- |
| **Email, Gmail SMTP** | Free | 2-Step Verification, app password, smtp.gmail.com 465/587 | SMTP 250 reply and a sender-set Message-ID: weak proof of acceptance only, no read receipt (I) | Consumer daily limit **U**; Workspace 100 recipients per message (D) | Content held by Google and the recipient's provider, not end-to-end (I) | **Best:** the mailbox stores and forwards (I) |
| Email, Outlook.com / M365 | Free | smtp-mail.outlook.com:587 STARTTLS; "requires Modern Auth / OAuth2" (D, Microsoft support) | As Gmail | **U** | As Gmail | As Gmail; OAuth2 makes unattended setup harder |
| **Zalo Bot Platform** | Free and Premium tiers exist (D, Terms III.4); **amounts U** (the pricing page errored; the terms give none) | In the Zalo app: OA "Zalo Bot Manager" → "Tạo bot" → token sent to the user's Zalo (D) | `sendMessage` returns `ok` and `result.message_id` (D); dedupe **U** | Monthly message quota **U** (not published on the pages read); text 1-2,000 characters (D) | Zalo states it is a technical provider; not end-to-end for bots (I) | Cloud store-and-forward (I); whether the user must message the bot first **U** (not in the terms) |
| **Telegram Bot API** | Free (D, bots FAQ) | @BotFather, user presses Start, POST `sendMessage` | `message_id` in the Message object (D); no idempotency key (D by absence) | About 1 message/s per chat; groups 20/min; about 30/s broadcast (D) | Cloud chats on Telegram servers, client-server encryption only; bots have no end-to-end chats (D/I) | Cloud store-and-forward (I). **Availability in Vietnam is contested (see below)** |
| ntfy.sh (public) | Free "as long as you don't abuse it" (D) | Random topic name, POST, install the phone app | Publish response has `id` and `time` (D); no client dedupe token; `sequence_id` can replace a message (D) | Burst 60; refill documented inconsistently (1/10 s vs 5 s); 4,096 bytes (D) | **Topic names on ntfy.sh are public; the topic name is the password** (D); not end-to-end; pushes via FCM/APNs | Server cache 12 h only (D) |
| ntfy self-hosted | Free software, hosting cost U | Run the server with ACL and token | Same API | Your own | Data on your host; phone push usually relays via ntfy.sh/FCM (I) | Server must stay up: poor fit for a sleeping laptop |
| Windows toast | Free | `winotify` (last release 2022) or `win11toast` 0.36.3 (2026-01-17) (O) | **None.** Tag/Group can replace a toast; no acknowledgement (D) | None | Nothing leaves the machine (I) | Scheduled toasts are dropped if the PC stays off past their window; Notification Center keeps up to 3 days (D); cannot reach the user away from the PC |
| Zalo OA API / ZNS | ZNS paid (O, third-party page, from 360 VND) | Needs an Official Account (a business) | U | U | U | Not suited to personal use (I) |
| Discord webhook | Free | Server → channel → webhook; the URL is the secret | `?wait=true` returns the message; no dedupe (D/I) | 429 with `Retry-After`; 2,000 characters (D) | Content kept by Discord; retention U | Server-side history persists (I) |
| Pushover (**PAID/OPTIONAL**, list only) | USD 4.99 one-time per platform (D) | Account plus app token | `request` id; emergency priority gives a `receipt` on acknowledgement (D) | 10,000/month (D) | Not end-to-end (I) | Queues for the device |

**Terms on automated and financial content**

| Channel | Finding |
| --- | --- |
| Zalo Bot | **Re-read by me (D), page "Cập nhật lần cuối: 20/4/2026", Terms §VIII.2.** The developer must not use the bot to produce content that "Vi phạm chính sách công, đạo luật chuyên ngành, hoặc các giới hạn pháp lý ..." with the example "sử dụng Output để ra quyết định trong lĩnh vực tài chính, y tế, pháp lý, giáo dục mà không có chuyên môn hợp pháp" (violating public policy or specialist legal limits, for example using Output to make decisions in finance, health, law or education *without lawful professional competence*). The prohibition is **conditional**, not a ban on all financial content, and "Output" is not defined on that page. §VIII.3 also lists automated decisions in specialist fields without verification by a competent expert **or a warning to the end user**. §III.1 requires telling end users they are dealing with automated software and labelling generated content. §VI.2 makes the developer responsible for any consequence, including financial loss. **No clause on proactive messages was found.** Whether a personal digest of conditional plans counts as "using Output to make financial decisions" is an interpretation (I) the user should accept knowingly; the digest's "analysis only, no order is placed" footer and "rank only, not a probability" label are consistent with the §VIII.3 warning wording |
| Telegram | Bot Developer ToS §5.2(b): a bot "must not harass or spam users with unsolicited messages"; nothing on investment content beyond bans on scams (D). Messages to yourself look compliant (I) |
| Discord | ToS §9 bans "spamming, auto-messaging, or auto-dialing people"; no financial-content clause (D). Self-notification is not spam (I) |
| ntfy | Terms ban spam, unconsented messages and rate-limit circumvention; "best effort", no guaranteed delivery (D) |
| Gmail, Outlook, Pushover, Windows | Not read (**U**) |

**Telegram in Vietnam (secondary sources only).** A government order to block Telegram is dated 2025-05-21 (O, news reports); OONI measurements from 2025-05-25 are reported only through a search summary (O, second-hand); access was reportedly restored around 2025-07 (I, a secondary source); VPN vendors claim the block continues (commercial, low weight). **Current status on the user's ISP is Unknown and must be tested from their network before choosing Telegram.**

**Popularity among Vietnamese users (all Inferred):** Zalo is the dominant messenger, so a Zalo message is the most likely to be seen; Telegram is common among traders but carries the block risk; email is universal; Discord is niche; ntfy and Pushover are very niche.

**Shortlist to offer the user (no channel is configured until they choose):**

1. **Email through Gmail with an app password.** Free, robust to a sleeping laptop, no end-user app. Weak delivery proof, and the digest content leaves the machine to the mail provider. Account type matters: Outlook.com needs OAuth2.
2. **Zalo Bot Platform.** Most likely to be read in Vietnam. Before choosing it, confirm free-tier pricing and quota (U), whether the user must message the bot first (U), and accept the conditional financial-use clause above.
3. **Telegram bot.** Best-documented API (free, `message_id`, clear limits). Choose only if a live test shows Telegram reachable on the user's ISP.

**Runner-up:** ntfy.sh with a random topic (simple, but the topic name is the only secret and the cache is 12 h). **Windows toast** is an optional local extra, never the only channel: no delivery proof, and it cannot reach the user away from the PC. Discord and Pushover are not recommended for this use.

**What would change the ranking:** a published Zalo free quota of roughly 100 messages a month or more, or Zalo confirming §VIII does not reach a personal digest, would move Zalo to first; a successful Telegram test from the user's ISP would move Telegram above Zalo; a confirmed consumer Gmail daily limit well above a few messages a day would settle email as first; if the user must be reached away from the laptop, any cloud channel beats toast and self-hosted ntfy.

**Fit with the outbox (§4.1):** email can carry `event_key` as its Message-ID (dedupe by the recipient is not guaranteed); Telegram, Zalo and Discord return a message id to store as `transport_msg_id` but offer no idempotency token, so a crash window can produce one labelled duplicate; ntfy's `sequence_id` can replace rather than duplicate (D), the only one with a replace primitive. This is why §5 proposes the A22 wording change.

### 4.4 Digest format (Q4)

Principles: holdings first (the only thing that may need action), then new conditional setups, then data quality; one screen; no streak language, no "hot" or "top pick" wording, no percent-gain promises; the score label stays the honest one required by handoff §10.2; always show as-of time and coverage so a thin day is visible; synthetic runs carry a banner that cannot be missed. Holding lines are never capped; new setups are capped (default 3, the rest "and N more in the app").

```text
[DEMO / SYNTHETIC DATA - not real market data]          <- only when meta.data_mode is not LIVE
AI Stock Scanner - end-of-day digest - session 2026-12-11
Analysed 2026-12-13 09:12 (LATE: catch-up, scheduled 15:40 on 2026-12-11)     <- only when late
Data as of close 2026-12-11. Coverage: 1,598 of 1,684 symbols (95%); VN100 complete.

1. HOLDINGS NEEDING REVIEW  (always shown first; never hidden by acknowledgement)
   DEF  EXIT_REVIEW   Close below the invalidation level 128.4 (rule X, plan #112).
        Sellable now: 0 (T+2 pending until 2026-12-15) - review does not mean you can sell today.
   (none)  when there are no holding warnings

2. NEW CONDITIONAL SETUPS  (3 of 7 shown; the rest in the app)
   ABC  ENTRY_SETUP   Conditional entry next session within 41.2-42.0; invalidates below 39.5;
        expires 2026-12-15. Model rank 12/146 (rank only, not a probability). Counter-argument: ...
   (No eligible opportunities today.)  when none - a valid result

3. CHANGES SINCE LAST DIGEST
   ABC  WAIT -> ENTRY_SETUP;  XYZ  ENTRY_SETUP -> EXPIRED

4. DATA QUALITY AND SYSTEM
   Missing: 86 symbols (list in the app). Corporate-action table updated 2026-12-10.
   Delivery: telegram 1 failed, retrying; backup: last copy 2026-12-11.
   Analysis only. No order is placed by this tool.
```

Open in the app for the full plans. The sample above is invented for illustration.

### 4.5 Scheduling and missed runs (Q5)

Built on R05 §4.4; R11 adds the data-completeness loop and the delivery interaction.

- **Trigger by completeness, not wall-clock alone.** The scheduled trigger only starts the command. The command decides from the exchange calendar and the run table. After the per-exchange ready time (R05: close plus a data-ready lag, 15:30 as a conservative placeholder, **not a measured latency**), it checks whether the benchmark index bar and the expected share of the universe exist for the session; if not, the run is `waiting_data` and exits. Each later trigger (the same command is registered on three triggers) re-checks. Within one process the poll is a bounded loop (suggested: every 10 minutes until a cutoff of about 18:00, after which the run is `partial` with the coverage shown). The numbers are Inferred design values.
- **Spacing and budget (from R05):** `waiting_data` has its own budget and a minimum spacing so wake-ups do not exhaust it; `blocked` states do not consume attempts.
- **Missed runs and catch-up:** "missed" is derived from the calendar and the run table, because a sleeping machine writes nothing. A catch-up run analyses the latest closed session, is stored with `on_time=0` and `late_by_s`, and its events carry `late=1`. `created_at` is the real creation time; **the digest says "LATE: scheduled for X, run at Y" and never presents the alert as on time (A27).**
- **Delivery after a long sleep:** pending events are re-evaluated by the same rules at wake-up. Holding warnings go first and are labelled late; stale setups past `deliver_by` are not pushed. If the machine slept three days the user gets one digest for the latest session, not three.
- **Time zone:** session dates are ICT dates, stored instants are UTC `Z` (R05 §4.3). Nothing in the key or the schedule uses naive local time.

### 4.6 Operational alerts (Q6)

Rule: push externally only what changes what the user can trust or what they must do; everything else is a banner or a digest footer. Operational events use `event_type='OPERATIONAL'` with their own key (`OPERATIONAL|-|system|CODE|session|vN`), so a persistent condition is announced once per session, not per retry.

| Condition | Code (examples) | Push to external channel | Banner | Digest footer |
| --- | --- | --- | --- | --- |
| Data source credential or licence needs a human (`AUTH_REQUIRED`, vnstock expired) | `VNSTOCK_AUTH_REQUIRED` | yes, once per session | yes | yes |
| Provider down or quota exhausted, cache used | `PROVIDER_ERROR`, `QUOTA_EXCEEDED` | no (retrying) unless it persists past the cutoff, then once | yes | yes |
| Partial coverage on a run | `PARTIAL_COVERAGE` | no | yes | yes (counts) |
| Analysis not run today (missed) | `RUN_MISSED` | no (nothing can be sent while the machine is off); shown on wake | yes | yes (LATE label) |
| Alert delivery abandoned or channel auth lost | `DELIVERY_ABANDONED`, `CHANNEL_AUTH_REQUIRED` | no (the channel is the problem) | yes, persistent | yes |
| Backup older than policy, restore epoch set | `BACKUP_STALE`, `RESTORE_EPOCH` | no | yes | yes |
| Calendar unconfirmed for the day | `CALENDAR_UNCONFIRMED` | no | yes | yes |

Exceptions to "push only what changes trust": an `INSUFFICIENT_DATA` on a real holding is a normal MEDIUM transition event (§4.2), not an operational one.

## 5. Impact on the handoff

- **Acceptance checks affected (§14):**
  - **A03** (idempotent re-run): key and `WHERE NOT EXISTS`, vintage in the key; prototype checks.
  - **A22** (transport failure): write-ahead `started` rows, bounded retries, original event preserved, abandoned state; transport itself still faked.
  - **A25** (empty scan): a digest event with the "no eligible opportunities" text and no transition events.
  - **A27** (sleep): LATE label, real `created_at`, `delivered_at` from acknowledgement only; Task Scheduler behaviour still needs the P6 test.
- **Proposed handoff changes (proposals only, nothing edited):**
  - §14 **A22** wording: "no signal loss or duplicate dispatch" → "no signal loss; no re-send after a *failed* attempt; after an *unacknowledged* send the item may be re-sent once with the same idempotency token, and where the channel cannot dedupe it is marked as a re-send". Reason: exactly-once delivery is not achievable without channel-side dedupe (§4.1).
  - §10.3: after "idempotency key", specify its parts as "security, context, state transition, session date and data vintage; never a wall-clock time"; add "an event is created in the same transaction as the plan state change; the delivery loop only reads events".
  - §10.3: add a transition table pointer (§4.2) and "new-setup event cap per run (default 3), configurable".
  - §10 config block (around line 470): add `alerts.max_new_setup_events: 3`, `alerts.retry_cap: 5`, `alerts.stale_setup_not_pushed: true`.
  - §16 "Preferred alert channel": replace the open question with the §4.3 shortlist.
  - **R05 Appendix A** (another track's file): add the R11 columns and the `started` status, as in §4.1.
- **Input for `docs/data_capabilities.md` / ADRs:** an ADR "Alert outbox and delivery semantics" can cite §1 and §4.1-4.2; none is needed for the channel until the user picks one.

## 6. Risks and traps found

- **The spec's four traps were each tested or designed against:** events in the delivery loop (no: created in the run transaction); wall-clock time in the key (no: session date and vintage); synthetic alerts to external recipients (blocked by a trigger and by `due()`); terms on bots handling financial content (see §4.3, partly Unknown).
- **A reused key hides a legitimate second event** if the vintage is missing (mutation-tested).
- **"Digest repeats the latest state" can look like a repeat alert.** Keep the digest to one message per session and vintage and keep events about changes only.
- **A restored database can re-fire alerts.** Needs the `restore_epoch` suppression and token log from R05 (not prototyped here).
- **Time of day matters for messages:** a setup valid "next session" is wrong after that session starts; `deliver_by` handles it for setups only.
- **Alert fatigue:** the cap and the "digest only" rows in §4.2 are the main control; more event types should be added only with evidence that they help decisions.

## 7. Open questions

- **Answerable later by research or a P5/P6 spike:** Task Scheduler behaviour after Modern Standby resume and `StartWhenAvailable` on this laptop (inherited from R05); the real time the daily bars become available; whether the chosen channel returns a usable message id; an acknowledgement and idempotency check against the real chosen channel with a harmless test message.
- **Product choice (PO):** should a correction that withdraws an already-alerted setup back to `WAIT` produce an INFO event (default here: digest only)?
- **Needs user input or real credentials:** the external channel and destination (nothing is configured until they choose); accepting that nothing is delivered while the machine is off or asleep; whether a second off-device channel is wanted for HIGH holding warnings.

## 8. Sources

| ID | Title / URL | Type | Version / access date |
| --- | --- | --- | --- |
| P1 | `research/notes/R11_evidence/outbox_proto.py` (15 checks; run `python -I research/notes/R11_evidence/outbox_proto.py`) | prototype (synthetic, fake transport) | 2026-12-13, SQLite 3.45.3 |
| R05 | [R05_findings.md](R05_findings.md) §4.3, §4.4, Appendix A | project finding | 2026-11-07 |
| H | `requirement/AI_Stock_Scanner_Agent_Handoff.md` §10, §14 (A03, A22, A25, A27), §15, §16, §19.2 Exchange 4 | project requirement | v1.0 |
| S1 | Telegram Bot FAQ, Bot API, Bot Developer ToS, Privacy Policy: core.telegram.org/bots/faq, core.telegram.org/bots/api, telegram.org/tos/bot-developers, telegram.org/privacy | official (sub-agent read) | 2026-12-13 |
| S2 | Zalo Bot Platform Terms `https://bot.zapps.me/docs/terms` (last updated 20/4/2026), create-bot `https://bot.zapps.me/docs/create-bot` (8/12/2026), sendMessage docs | official (terms clause **re-read by me**, rest sub-agent) | 2026-12-13 |
| S3 | Google Workspace SMTP limits; Microsoft Outlook.com POP/IMAP/SMTP support page (OAuth2) | official (sub-agent read) | 2026-12-13 |
| S4 | Microsoft Learn: App notifications overview, scheduled toasts, manage app notifications, UX guidance; PyPI `winotify` 1.1.0 (2022-02-07), `win11toast` 0.36.3 (2026-01-17) | official / registry (sub-agent read) | 2026-12-13 |
| S5 | ntfy docs: faq, publish, subscribe/api, privacy, terms (docs.ntfy.sh) | official (sub-agent read) | 2026-12-13 |
| S6 | Discord: discord.com/terms (§9), webhook and rate-limit pages (docs.discord.com) | official (sub-agent read) | 2026-12-13 |
| S7 | Pushover pricing and API (pushover.net/pricing, pushover.net/api) | official (sub-agent read) | 2026-12-13 |
| S8 | Telegram block in Vietnam: Al Jazeera and RFA (order of 2025-05-21), OONI via search summary, vietnamspot.ru (restoration), VPN vendor claims | news / secondary | 2026-12-13 |
| S9 | Zalo ZNS price (nhanh.vn, undated, third party) | practitioner | 2026-12-13 |
