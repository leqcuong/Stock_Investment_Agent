# ADR-012 — Telegram and Zalo bots as phone channels, one message per run, detail level 2 by default

- **Status:** Accepted by the owner 2026-12-28 (channels, detail level, daily message, reminder rule). Implemented the same day; not yet exercised against the real Telegram or Zalo service.
- **Related:** [ADR-011](ADR-011-alert-outbox-and-delivery.md) (this fills its item 9), [ADR-005](ADR-005-packaging-secrets-scheduling.md), [SPEC v4](../spec/SPEC-v4-external-alerts.md).

## Context

ADR-011 left the external channel open. The owner wants both Telegram and Zalo, as much detail as possible, a message every day, and a reminder only when the TCBS session is ending or over.

TCBS iFlash terms 3(c) forbid giving third parties any data received through the API, **including processed data**, without written approval. Bot messages are stored on the provider's servers. The terms do not say whether a message to oneself counts.

## Decision

1. **Both channels** behind one interface (`alerts/channels.py`, standard library only). They are independent: a failure of one does not affect the other.
2. **Detail level 2 is the default** (ticker, state, close, stop, entry cap). The owner chose this for personal use and has put the question to TCBS. Levels 0 and 1 stay available and are the fallback if TCBS refuses. No level carries quantity, cost, profit and loss, equity or FHSC statements.
3. **One message per run and channel**, built from a structured `brief` stored in the DIGEST event. Delivery rows stay per event. A new vintage with nothing changed for the reader is closed as `NOTHING_NEW`.
4. **Activation time per channel** in the append-only `channel_log` (scanner migration 8). Older events are never offered.
5. **Three consecutive authentication failures stop the channel** until it is set up again. A Zalo 429 means the monthly quota and waits for the next month.
6. **Tokens and chat ids live only in Windows Credential Manager.** Both APIs carry the token in the URL, so errors are reduced to a code outside the `except` block and redirects are refused.
7. **Outbound only.** Incoming messages are read once, during pairing, and only a private chat that sends the one-time code is accepted.

## Consequences

- `docs/THIRD_PARTY.md` no longer says that nothing leaves the computer.
- A send whose outcome is unknown (timeout, crash) is repeated once it is due and labelled "có thể trùng": neither API offers an idempotency token.
- Zalo's docs describe `getUpdates` as for development and testing. It is used only for pairing.
- Unverified: Zalo's free quota, and whether a Zalo bot may start a message long after the owner's last one.
- Runner-up: Telegram only, level 0. Simpler and safer under the TCBS terms, but not what the owner asked for.
