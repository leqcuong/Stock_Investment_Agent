# AI_Stock_Scanner — User Manual

Version for build S3 (2026-12-13). Covers what works today and says plainly what does not yet.

## 1. What this tool is, and is not

**It is** a private, local tool that helps you keep track of the Vietnamese stocks you actually own: your fills, your cost, your stop, how many shares you could sell at the next open, and a warning when a position meets one of your exit conditions.

**It is not** an order-placing tool, a broker connection, or a recommendation service. You place every order yourself at your broker. It never sends an order, and nothing it prints is advice or a promise about price.

Three limits to keep in mind every day:

1. **End-of-day only.** It judges positions on the **closing** price. A stop breached on the close is reported that evening; the sale could only happen at a later open, possibly at a worse price (a gap). It cannot protect you during the trading session.
2. **Estimates.** Prices come from a data vendor (adjusted, unverified against raw prices). Corporate actions on your holdings (bonus shares, splits, rights) are not modelled. Fees and tax are only what you type in.
3. **Some rules are experimental** (the trailing stop and the default profit target). They are labelled `EXPERIMENTAL` wherever they fire. No research has validated their numbers yet.

## 2. What works today, and what does not

| Area | Status |
|---|---|
| Record buys and sells, fix mistakes, import from CSV | **Works** |
| Save a stop / target / time exit per position | **Works** |
| Record what your broker app shows (sellable quantity) | **Works** |
| `holdings` report: P&L, stop distance, sellable quantity, alert state | **Works** (reads the data that is on disk) |
| Data freshness report and exchange calendar | **Works** |
| **Refreshing prices from the internet** | **Blocked**: the installed vnstock library is rejected by its licence server. Your newest prices are from **2026-11-05**. Until this is resolved, every position will show as stale (see section 8) |
| Saved alerts, daily digest, local inbox (`run`, `digest`, `inbox`) | **Works**. Alerts appear only in this tool's inbox: there is no phone, email or chat delivery, because you have not chosen a channel |
| Buy plans for new stocks, position sizing | Not built yet (S4) |
| Dashboard screens, scheduler, backups | Not built yet (S5) |

## 3. Opening the tool

Open a terminal (PowerShell) in the project folder `d:\AI\VN_Stock_Scanner` and run commands like this:

```powershell
& ".\.venv\Scripts\ai-scanner.exe" holdings
```

To save typing, define a shortcut for the session:

```powershell
Set-Alias ais "d:\AI\VN_Stock_Scanner\.venv\Scripts\ai-scanner.exe"
ais holdings
```

The examples below use `ais`. First checks:

```powershell
ais --version
ais demo            # labelled SYNTHETIC; safe, writes only to data\demo
ais check-sqlite    # warns if this machine's SQLite build is older than the safe versions
```

`ais check-sqlite` currently prints a **warning** on this machine (SQLite 3.45.3). It is a known, recorded risk with a rare trigger (see section 12); it does not stop the tool.

## 4. Your first position, step by step

Prices are **whole VND per share** (write `25450`, not `25.45`). Dates are `YYYY-MM-DD`, the **trading session** of the fill.

### 4.1 Record the buy

```powershell
ais trade add --ticker FPT --side buy --date 2026-12-09 --qty 100 --price 100000 --fee 15000
```

- `--fee` is the **total fee in VND** from your broker's confirmation. Leave it out if you do not know it. A missing fee is allowed but P&L is then shown as **gross** and flagged.
- The tool refuses: a future date, a weekend or exchange holiday, a ticker not in the symbol list (a typo guard; add `--allow-unknown` to override), a quantity or price that is not a whole number.

### 4.2 Save the plan (your stop)

```powershell
ais plan --ticker FPT --stop 95000
ais plan --ticker FPT --stop 95000 --target 115000 --time-exit 12 --note "breakout, stop under last low"
```

- **Stop** (required): if the **close** is at or below it, the position is `INVALIDATED`. It must be **below your average cost**; the tool refuses a stop at or above cost because the risk rules would be meaningless.
- **Target** (optional): if the close reaches it, `TAKE_PROFIT_REVIEW`. If you give none, an experimental default (cost plus two times your risk) is used and labelled.
- **Time exit** (optional, in sessions): the default is 10. The sale would happen at the **open** of the Nth session after you entered. The report warns on the close of the session before.
- Saving a new plan replaces the old one for that ticker; the old one is kept in the history.
- A position with **no plan** shows `INSUFFICIENT_DATA` (reason: no plan). Set a stop for every holding.

### 4.3 Record what your broker shows (recommended)

Open your broker app, look at the position, and enter it:

```powershell
ais broker --ticker FPT --as-of 2026-12-11 --qty 100 --sellable 0
```

The tool's own count of sellable shares is an estimate from the settlement rule. **Your broker's number always wins**: the report uses the smaller of the two. A snapshot older than your last trade, or more than 5 sessions old, is ignored and flagged. If the broker quantity differs from your ledger the report says `ledger and broker disagree`; check for a missed trade, a bonus-share event, or a typo.

### 4.4 Look at the report

```powershell
ais holdings
```

## 5. Reading the holdings report

Example:

```
[HIGH] FPT  INVALIDATED   qty 100  avg cost 100,150  mark 94,000 (2026-12-11)  P&L -615,000 VND (-6.14%)
    stop 95,000 (the mark is 1.1% below the stop)  held 2 sessions  time-exit open 2026-12-23
    sellable at next open (2026-12-14): 0 of 100
    - close 94,000 is at or below the stop 95,000
    notes: nothing sellable; settlement dates cross days the calendar has not confirmed
```

| Field | Meaning |
|---|---|
| `[HIGH]` etc. | How urgent. HIGH is shown first. |
| State | The condition (table below) |
| avg cost | Total cost including the buy fee, divided by shares still held |
| mark | The newest closing price in the data, with its date. **Check this date** |
| P&L | Mark value minus cost. Gross if fees are missing. It is not reduced by the cost of selling |
| stop … % | Distance between the mark and your stop |
| held N sessions | Trading sessions since the entry session |
| time-exit open | The open on which a time-exit sale would happen |
| sellable at next open | Shares that could be sold at the next open, after the settlement rule and your broker cap |

### States

| State | Trigger (evaluated on the close) | Urgency |
|---|---|---|
| `INVALIDATED` | Close is at or below your stop | HIGH |
| `EXIT_REVIEW` | Time exit is due, **or** the experimental trailing stop was breached | HIGH |
| `TAKE_PROFIT_REVIEW` | Close is at or above your target | HIGH |
| `INSUFFICIENT_DATA` | No plan, no price data, or data is stale and nothing has triggered on the last known bar | MEDIUM |
| `HOLD` | Nothing to report | info |

If several apply, the first row wins and every reason is listed. A HIGH state is **never hidden** because you cannot sell yet; it tells you when you can.

### Notes (flags)

| Note | What to do |
|---|---|
| data is stale | The newest bar is behind the last completed session. Do not treat the mark as current |
| no plan/stop saved | Run `ais plan` |
| sellable quantity not confirmed by the broker | Run `ais broker` |
| ledger and broker disagree | Reconcile (section 9) |
| cannot be sold yet (T+3 open rule) | Shares are too new; the earliest eligible date is shown |
| fees/tax missing: P&L is gross | Add the fee/tax from your broker confirmations |
| closed at the floor | A sale may not fill |
| stop is not below cost | R-based rules (trailing, default target) are off; fix the plan |
| settlement dates cross days the calendar has not confirmed | A date was counted through days not yet confirmed as sessions |

## 5b. Daily routine: run, digest, inbox

`holdings` shows the live state on demand. `run` is the once-a-day step that **records** what changed and files it in your inbox:

```powershell
ais run              # analyse every holding, save alert events, write the digest, deliver to the inbox
ais digest           # show the latest end-of-day digest again
ais inbox            # unread alerts, HIGH first
ais inbox ack all    # mark them read (nothing is deleted)
ais inbox --all      # include ones you already read
```

What to expect:

- **An alert is created only when a position's state changes**, for example `HOLD -> INVALIDATED`. The same state on the next day does **not** alert again; it appears in the digest instead. A position that stays `INVALIDATED` for a week gives one alert and seven digests.
- **HIGH alerts** (`INVALIDATED`, `EXIT_REVIEW`, `TAKE_PROFIT_REVIEW`) are never suppressed, whether or not you acknowledged an earlier one, and whether or not you can sell yet. **MEDIUM** is `INSUFFICIENT_DATA` (cannot be evaluated) and a data-source problem. Recoveries (for example `INVALIDATED -> HOLD`) are digest-only.
- **Running twice is safe.** A second `run` for the same session with nothing changed says `replay` and creates nothing. If you changed something (a trade, a stop, new prices) it starts a new "vintage" and creates alerts only for real state changes.
- **LATE label:** if the next session's open (09:00) has already passed when `run` happens, the run and its alerts are marked LATE: you may have traded before the analysis. Run it each evening after the close; do not rely on it for the morning of the same day.
- **`partial`** means prices are behind the last completed session. The digest says so, and nothing in it is current.
- **`ais run --auto`** is for a future scheduler; you do not need it.
- The digest has four parts: holdings needing review (never capped), new conditional setups (**not available yet**: an empty section says nothing about the market), changes since the last digest, and data quality (stale prices, blocked refresh, missing broker confirmation, backup reminder).

## 6. The settlement rule (why shares are "not sellable yet")

On daily data the earliest **executable** sale of a lot is the **open of the third session after the trade session**. Example: bought Monday 2 November → first sellable open Thursday 5 November; bought Tuesday 3 November → Friday 6 November. Weekends and exchange holidays are skipped.

Brokers may release shares earlier (the T+2 afternoon). The tool does not assume that, because a daily bar cannot tell the morning from the afternoon. Your broker snapshot is the live truth; the report takes the smaller figure.

## 7. Selling and fixing mistakes

### Record a sale

```powershell
ais trade add --ticker FPT --side sell --date 2026-12-15 --qty 100 --price 108000 --fee 16000 --tax 10800
```

- `--tax` applies to sells only; copy it from the broker confirmation. The tool has **no built-in tax rate** (the legal text is not yet verified).
- A sale consumes your **oldest shares first** (FIFO). If your broker allocates differently, cost per lot may differ slightly.
- The tool refuses a sale larger than what you held on that date.

### See, correct, or cancel

```powershell
ais trade list                       # every record, voided ones marked
ais trade void 7 --reason "entered twice"
```

Records are **never edited or deleted**: a wrong record is voided with a reason and entered again correctly. A void is refused if a later sale depends on that purchase. A closed position drops off the report; its realised P&L appears in the footer.

### Import many trades from a CSV

Columns (header required): `date,ticker,side,quantity,price` and optionally `fee,tax,note`. Do not put thousands separators in the file unless the number is quoted.

```powershell
ais trade import fills.csv --dry-run     # checks everything, writes nothing
ais trade import fills.csv
```

The import is **all or nothing**: one bad line (reported with its line number) rejects the whole file. A line identical to an existing record is refused as a probable re-import (`--allow-duplicates` overrides).

## 8. Data, freshness and the blocked refresh

```powershell
ais freshness         # read-only: how current are the local prices?
ais calendar-sync     # rebuild the exchange calendar from the bars on disk
ais refresh           # try to top up prices (see below)
```

`freshness` prints, for example: *STALE. Latest bar 2026-11-05; expected session 2026-12-11; 26 session(s) behind.* It also says nothing derived from stale data may be presented as current. "Coverage" (for example 908 of 1,344 stocks) counts stocks that did not trade that day as missing, so it is not a defect rate.

`refresh` runs the existing price downloader in its own environment. **Today it records a blocked run** with the code `VNSTOCK_AUTH_PROTOCOL`: the licence server rejects the installed vnstock version. This needs **your decision**, not a retry:

1. upgrade vnstock to generation 6 (a breaking change for the downloader), or
2. run `vnstock register` in your own terminal (never paste a key into a chat), or
3. choose another data source.

A refresh covers the **indices plus symbols you name** (`--symbols FPT,VCB`) plus your watchlist; `--all` downloads every live stock and takes **about 4 hours**. The downloader waits 10 seconds between calls on purpose. Until the refresh works, entering a new position gives a report with stale prices.

## 9. Troubleshooting

| Message or symptom | Meaning and fix |
|---|---|
| `error: ... is not in the symbol list` | Likely a typo. Fix it, or add `--allow-unknown` if the code is real |
| `... was not a trading session` | Weekend or known holiday. Check the date |
| `sell of N ... exceeds the M held (this trade)` | You are selling more than the ledger holds on that date. Check for a missing buy |
| `a stop must sit below the cost` | Lower the stop below the average cost |
| `date must be YYYY-MM-DD` | Use `2026-12-09` |
| `price must be a whole number of VND` | Write `25450`, not `25.45` |
| `another run is active` (refresh) | A previous run is still running. A run left over from a crash is abandoned automatically after 12 hours |
| Every position says `INSUFFICIENT_DATA` / stale | Prices are old (section 8) |
| `run: replay ... nothing new created` | Nothing changed since the last run of this session. This is normal |
| `run: another run is active` | A run is in progress, or one crashed; a stuck run is abandoned automatically after 12 hours |
| An alert appeared as LATE | The analysis ran after the next open. Check the digest's as-of date before acting |
| `ledger and broker disagree` | Compare `ais trade list` with the broker. Common causes: a missing trade, a bonus-share or dividend-in-shares event, a typo |
| `holdings` shows "No open positions" | Nothing is recorded (or everything was sold) |

## 10. Settings (optional)

Everything works without a settings file. To change the experimental rules, copy `configs\example.yaml`, edit it, and add `--config path\to\file.yaml` after the command name (for `trade`, right after `trade`):

```yaml
sell_rules:
  time_exit_sessions: 10     # default exit open = Nth session after entry
  trail_atr_multiple: 3.0    # trailing stop = highest close since entry - 3 x ATR14
  trail_activation_r: 1.0    # trailing starts once the high is at least entry + 1R
  target_r_multiple: 2.0     # default target when a plan names none (null = off)
```

"R" is your risk per share: average cost minus your stop. The file may not contain secrets (keys, tokens, passwords); the tool refuses it. Environment variables starting `AIS_` override the file.

## 11. Where your data lives, and backup

| File (in `data\`) | Holds |
|---|---|
| `app_state.sqlite` | **Your records**: trades, plans, broker snapshots, watchlist |
| `scanner.sqlite` | Run history, calendar, alert events and delivery log, state history |
| `market_daily.sqlite` | Downloaded prices (2.5 million rows; can be re-downloaded) |

**There is no automatic backup yet**, and `data\` is excluded from version control, so nothing else holds a copy. Until the backup feature is built, copy `app_state.sqlite` (and its `-wal` / `-shm` files if present) to another drive or cloud folder after each time you record trades, with the tool not running. Your trade records are the only part you cannot re-create.

Nothing is sent anywhere: no account, no cloud, no broker login. Do not paste any vnstock key or password into the tool, a file or a chat.

## 12. Known limits

- **SQLite build** on this machine predates a fix for a rare database-corruption bug. The design (one writer per file) lowers the risk; do not run two copies of the tool writing at once.
- **Corporate actions** on holdings are not applied automatically.
- **Prices are adjusted-only** and unverified against raw prices.
- **No sale-tax or fee rates** are built in; enter what your broker charged.
- **2 January 2026** is marked closed in the calendar from missing bars alone, not an official notice.
- **Trailing stop and default target** are experimental.
- **Alerts reach only the in-app inbox.** There is no push to a phone: you must run `ais inbox` or `ais run`. External channels (email, Zalo, Telegram) are not configured and not built.
- **One alert per state change.** If you edit a stop and the state flips back and forth, each qualifying flip is a new alert; the same state persisting is not repeated.
- **Venue unresolved** for a ticker uses the 7% HOSE price band for the floor-lock label.

## 13. Command reference

| Command | Purpose |
|---|---|
| `run [--quiet]` | Record state changes as alerts, write the digest, deliver to the inbox |
| `digest [--session D]` | Show the latest (or a given session's) digest |
| `inbox [--all]` / `inbox ack all` / `inbox ack EVENT_ID` | Unread alerts / mark read |
| `holdings` | Status of every open position (read-only) |
| `trade add --ticker T --side buy\|sell --date D --qty N --price P [--fee F] [--tax X] [--note ..]` | Record a fill |
| `trade list` / `trade void ID --reason ".."` / `trade import FILE [--dry-run]` | Review, cancel, bulk-add |
| `plan --ticker T --stop P [--target P] [--time-exit N] [--note ..]` | Save the stop and exits |
| `broker --ticker T --as-of D --qty N --sellable M` | Record the broker's figures |
| `freshness` | Price currency report |
| `calendar-sync` | Rebuild the exchange calendar |
| `refresh [--symbols A,B] [--all]` | Download newer prices (blocked today) |
| `demo` | Synthetic demonstration |
| `check-sqlite` | SQLite safety check |
| `init-db [--data-mode real]` | Create or upgrade the databases (done automatically when needed) |

## 14. Glossary

- **Close / open:** the last (ATC) price of a session / the opening-auction (ATO) price.
- **Mark:** the newest closing price used to value a position.
- **R:** risk per share (average cost minus stop).
- **ATR14:** average daily trading range over 14 sessions, used by the experimental trailing stop.
- **FIFO:** oldest shares are treated as sold first.
- **Floor / ceiling:** the daily price limits (7% on HOSE, 10% on HNX, 15% on UPCoM).
- **Stale:** the newest price is older than the last completed session.
- **Void:** cancel a mistaken record while keeping it in the history.
