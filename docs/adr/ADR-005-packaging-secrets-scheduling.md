# ADR-005 — uv and Python 3.13 x64, keyring for secrets, Task Scheduler as a nudge over an idempotent command

- **Status:** Proposed 2026-12-13 (Tech Lead synthesis of R05). Awaiting owner acceptance.
- **Related:** [R05](../../research/findings/R05_findings.md) §4.3–4.7, [ADR-004](ADR-004-storage-and-run-model.md), [ADR-011](ADR-011-alert-outbox-and-delivery.md), [synthesis](../synthesis/SYNTHESIS.md) C24.

## Context

The machine is a laptop with Modern Standby that once slept about 3.3 days and is sometimes shut down. uv defaulted to a 32-bit Python 3.13 and LightGBM ships only a 64-bit wheel. Piped stdout dies on Vietnamese text unless Python runs with `-X utf8`. Keyring entries up to 1,000 characters worked and 1,300 failed.

## Decision

1. **Environment:** uv with `.python-version` = `cpython-3.13-windows-x86_64`, a committed lock file, `exclude-newer` set at lock time. The app has its **own** environment; **vnstock lives in a separate environment** and is called as a subprocess by the crawler (never imported by the app; the crawler probes `python -I -c "import struct,vnstock"` and refuses a 32-bit or vnstock-less interpreter).
2. **Secrets:** pydantic-settings (env over YAML; `null` means unknown); secrets in Windows Credential Manager through `keyring`, chunked at about 500 characters, with a DPAPI-file fallback; never in YAML, SQLite, logs or `session_state`; a CI canary pushes fake secrets through arguments, f-strings, dicts, headers, URLs and tracebacks and greps logs, fixtures and databases.
3. **Scheduler:** one Windows Task Scheduler task with three triggers (daily 15:40 ICT, logon, resume), principal InteractiveToken (no stored password), all running the same `ai-scanner run --auto`. Correctness lives in the command: it decides from the exchange calendar and the run table; Task Scheduler only nudges. "Run whether logged on or not" is refused. The app prints the task XML; **the owner registers it**.
4. **Errors that need a human** (`AUTH_REQUIRED`, `AUTH_EXPIRED`, expired or disabled vnstock) are `blocked`, not `failed`: they do not consume retry budget and retry on the next trigger after the credential or build changes. Last-success timestamps and caches are kept; no fresh-data claim is made.
5. **Logging:** JSON lines with an allow-listed set of fields and a redaction filter; never store raw exception text in the database.
6. **UI:** Streamlit, with `.streamlit/config.toml` committed (telemetry off, local address); a one-day Playwright spike before relying on `st.data_editor`.

## Consequences

- **P0 re-locks** (the October pins are stale) and re-evaluates the "two weeks old" release rule.
- **P6 must test on the real laptop:** `StartWhenAvailable` for a plain daily trigger, the resume trigger under Modern Standby, and keyring access from a task context. **All three are Unknown today.** If the resume trigger does not fire, the logon trigger plus app launch plus the missed-run banner are the primary mechanism.
- Nothing runs while the user is logged off or the machine is off; the user must accept this.
- Runner-up: run `run --auto` only on app launch plus a manual `run --now`. Always available as the fallback.
