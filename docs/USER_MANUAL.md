# AI_Stock_Scanner — User Manual

Version for build S5 (2026-12-14). Covers what works today and says plainly what does not yet.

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
| **Refreshing prices from the internet** | **Works** through TCBS, after you enter the day's Smart OTP in your own terminal (`vnstock auth tcbs`, section 8) |
| Saved alerts, daily digest, local inbox (`run`, `digest`, `inbox`) | **Works**. Telegram and Zalo messages are optional (section 5f) |
| Market ranking and buy plans: entry band, default stop, time exit, size limit, record the fill against the plan (`run`, `buy ...`) | **Works**; a personal size needs your equity (section 5c) |
| Backtest of the filter, weekly status, machine-learning trial (`backtest ...`) | **Works** once the statements are downloaded (section 5g) |
| Verified backups, restore drill, restore (`backup ...`) | **Works**: copies go to a folder you choose (section 11) |
| Automatic daily run (Windows Task Scheduler) | **Ready to register**: the tool prints the task, you register it (section 5d). Not registered until you do it |
| Screens in your browser, in Vietnamese (`ui`): *Bàn theo dõi* (the desk), *Tín hiệu*, *Thị trường*, and *Sổ của tôi* (your records) | **Works** on this computer only (section 5e) |
| Price signals on the chart, with what each one was followed by in the past | **Works**; they describe, and none has shown an edge (section 5h) |
| Statement score out of 10, strengths and weaknesses | **Works** for names whose statements were read (section 5i) |
| Paragraphs written by AI from the statement score | **Off** until you switch them on: they send data out and cost money (section 5i) |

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
ais analyze FPT      # commentary and the 7-criteria checklist of one stock, from the latest run (Vietnamese)
ais watch add FPT    # put a ticker on the watchlist (also: watch remove FPT, watch list)
```

What to expect:

- **An alert is created only when a position's state changes**, for example `HOLD -> INVALIDATED`. The same state on the next day does **not** alert again; it appears in the digest instead. A position that stays `INVALIDATED` for a week gives one alert and seven digests.
- **HIGH alerts** (`INVALIDATED`, `EXIT_REVIEW`, `TAKE_PROFIT_REVIEW`) are never suppressed, whether or not you acknowledged an earlier one, and whether or not you can sell yet. **MEDIUM** is `INSUFFICIENT_DATA` (cannot be evaluated) and a data-source problem. Recoveries (for example `INVALIDATED -> HOLD`) are digest-only.
- **Running twice is safe.** A second `run` for the same session with nothing changed says `replay` and creates nothing. If you changed something (a trade, a stop, new prices) it starts a new "vintage" and creates alerts only for real state changes.
- **LATE label:** if the next session's open (09:00) has already passed when `run` happens, the run and its alerts are marked LATE: you may have traded before the analysis. Run it each evening after the close; do not rely on it for the morning of the same day.
- **`partial`** means prices are behind the last completed session. The digest says so, and nothing in it is current.
- **`run --auto`** is what the scheduled task runs (section 5d): it tries to top up prices first (a blocked refresh does not stop the analysis), analyses, then makes a verified backup.
- The digest has four parts: holdings needing review (never capped), conditional buy setups for the next session (an empty section says nothing about the market), changes since the last digest, and data quality (stale prices, blocked refresh, missing broker confirmation, and the **backup status**).
- **Market snapshot.** Each `run` also computes, for every active ordinary stock on HOSE, HNX and UPCoM (plus anything you hold or have a plan for): trend (SMA20/50/200), RS20 percentile against VNINDEX, the risk notes, ATR14, 20-session median turnover, RSI14 and MACD (descriptive only), next-session ceiling and floor, a set of coded comments and the checklist C1–C7. It is stored with the run, so `analyze` and the screens show exactly what the digest saw; nothing is recomputed on demand. "x/7" describes; it is not a score and nothing is sorted by it. When prices are behind, every comment ends with "(dữ liệu ngày …)".
- **Watchlist.** Each `run` gives every watched ticker one state (EXPERIMENTAL rules): `ENTRY_SETUP` (close above SMA20 and RS20 percentile at or above 90), `WEAKENING` (it was a setup in the previous session, or the close just crossed below SMA20), `WAIT`, `INSUFFICIENT_DATA` (no price, stale prices or not ranked), or `HELD` (you own it: the holdings rules apply instead). A new `ENTRY_SETUP`, and `WEAKENING` after a setup, raise a MEDIUM alert; other changes appear in the digest's WATCHLIST section only. Watching is not owning: a watched name never shows a quantity to sell. Running twice in a session gives the same states and no new alert.
- **Market scan.** Each `run` also ranks the market with the filter `RS20-SMA20` and, when the ranking can be trusted, builds the buy plans for you (section 5c). *Candidates* (Ứng viên) meet C1 (close above SMA20) and C2 (RS20 percentile at or above 90); plans are made for at most 5 of them, highest RS20 first. **Risk notes** (shown as a comment and in the plan; they never drop a name): parent profit of the last four quarters not positive (`X1_LOSS`), equity not positive (`X2_NEG_EQUITY`), ATR14 above 12% (`X3_VOLATILE`), the signal day closed at the ceiling (`X4_CEILING`), close more than 4 × ATR14 above SMA20 (`X5_EXTENDED`). A name without usable statements is flagged. *Near* (Gần đạt) names miss exactly one of the two (EXPERIMENTAL: a percentile within `near_pct_band` points of 90, or a close below SMA20); they are for looking at, never planned. No plan is made when the prices are behind the session, when fewer than `coverage_min` (80%) of the liquid names have a price for the session (`PARTIAL_RANKING`, with the exact counts), or when too few names can be ranked. `NO_CANDIDATES` is a valid result, not a market call. The digest's section 2 says which case applied. UPCoM names carry the note "ngoài phạm vi mô phỏng khớp lệnh": the fill rules were not checked for UPCoM. Running twice in a session never duplicates a plan.
- **Plan results.** When a plan reaches its time exit (t+11), `run` stores once what it would have returned: bought at the entry session's open, sold at the exit session's open, after the placeholder costs, plus whether a close touched the stop. Skipped plans are measured too (`NOT_FILLED`: the open was above the cap), so you can judge the skip rule. `ENTRY_UNOBSERVED` (no bar on the entry day) and `CA_UNRESOLVED` (the price history was replaced by `refresh --rebase` on or after the signal day, so its prices no longer match the plan's) have no return. See them per week with `ai-scanner buy results` or in the desk's last group, *Kết quả kế hoạch*. It is always a **small sample**: a few weeks of plans prove nothing about the rule.
- **Financial statements (optional, weekly).** `ai-scanner fundamentals` reads the quarterly income statement, balance sheet and cash flow, plus the source's annual ratios, of the names that matter to you: held names first, then open buy setups, the watchlist, the latest scan's *Ứng viên* and *Gần đạt*, then the other ranked names, the longest unread first (at most `fundamentals.max_symbols`, 100, about 75 seconds each, so up to about two hours; the rest follow the next Saturday). A name read within `fundamentals.refetch_days` (7) is skipped; `--force` reads it again, `--symbols FPT,VCB` reads just those, `--liquid` reads every name that ever passed the liquidity gate since 2022 (for the backtest; about 400 names, 7 to 8 hours, and running it again continues where it stopped), `--plan` only lists what would be read. Each read also stores the name's corporate events (dividends, bonus shares, rights). It needs `fundamentals.source: fhsc` in your settings (or `AIS_FUNDAMENTALS__SOURCE=fhsc`) and your FHSC Open API key stored with `vnstock keys set fhsc` **in your own terminal** (the tool never sees the key). Every value is kept with the date it was first seen, so a restated quarter keeps both numbers. If the key has expired the run stops (`blocked`), the numbers already stored stay, with the date they were read. A statement read never holds up the daily refresh or `run`. The numbers are shown in the Board's *Tài chính* tab and by `analyze`; A loss over four quarters or negative equity keeps a name out of the candidates (see *Market scan*); beyond that the numbers describe the company and never rank it or raise an alert.
- **Key expiry.** FHSC keys last 30 days. When `fundamentals.source` is set, *Hệ thống* shows how many days are left; from `fundamentals.key_warn_days` (5) days before, the desk and the digest remind you to create a new key on the FHSC site and store it with `vnstock keys set fhsc`.
- **Adjusted history of a name you hold.** When `refresh --rebase` replaced the price history of a name you hold, on or after the day of your oldest open lot (a dividend, bonus shares or a split), the desk, *Vị thế* and the digest say so: the chart and the mark are now adjusted, **your recorded cost is not**, so P&L and the distance to your stop mix the two. Check the corporate action, update your stop if needed, then press **Đã xem**. The warning comes back if the history is replaced again.
- **Market context** in the digest (STRONGER / WEAKER / MIXED: VNINDEX against its SMA50, and the share of eligible names above their SMA20) is observational and EXPERIMENTAL. It never blocks a buy plan: when the market is `WEAKER` or its state is unknown, the digest, the desk and each new plan carry a warning. Thresholds are under `analysis:` in the settings file.
- **A normal `run` also makes a verified backup** (skipped if one was made in the last hour; `--no-backup` turns it off).

## 5c. Buying: plans, size limits and recording the fill

A **buy plan** is a *conditional setup for you to review*. It is not an order and not advice. It comes from the filter `RS20-SMA20` (20-day return against VNINDEX, percentile at least 90, close above its 20-day average; at most 5 names, highest RS20 first). The ranking is an observation from a fixed rule; neither the research nor the backtest (section 5g) has shown that it beats the average stock after costs. Every plan lists reasons *not* to act.

**Usually nothing to do:** the daily `ai-scanner run` ranks the market and saves the plans when the data is current (section 5b, Market scan). Read them on the desk, on *Kế hoạch mua* or with `ai-scanner buy list`.

Each plan shows: the entry session (the next trading day), the **limit cap** (1.02 x the signal close, rounded down to the tick, inside the exchange band), the band, a **default stop** (the cap minus 2 x ATR%, between 3% and 12% - **experimental**, replace it if you have a better level), the time-exit date, and the **size limit**.

**Stale data is refused.** When the prices are behind the latest session no plan is made, and the digest says so.

**Step 1: read the size limit.** It is the *most* you could buy under your own limits (defaults: planned loss at most 0.5% of equity, stress loss at most 1%, one name at most 10%, one theme at most 20%, total open risk at most 1.5%, joint stress at most 3%, your cash, and 0.1% of the 20-day median volume). It is a ceiling, not a target.

- **Your equity is not set**, so today it says *cannot be assessed* and shows **examples only** at 100m, 500m and 2,000m VND. Those are not your size.
- For a personal limit add to your settings file (section 10): `account:` with `equity_vnd`, `cash_vnd`, `debt_vnd` and `as_of`. All four are needed. A missing `as_of`, or one older than 3 days, makes the size *cannot be assessed* again instead of guessing. Use `debt_vnd: 0` if you have no margin debt.
- *Cannot be assessed* is never the same as zero. A size of **0** means a limit is known to be used up (for example you already hold the name).
- Fee and tax rates in the size are **placeholders** (0.15% each way, 0.1% sale tax) until you enter your broker's tariff under `sizing:`. The 4% / 6% drawdown brake is **not active** (the tool has no equity history).

**Step 2: decide and record.**

```
ai-scanner buy list                                   # open plans and their ids
ai-scanner buy show "AAA|2026-12-14|r0"
ai-scanner trade add --ticker AAA --side buy --date 2026-12-15 --qty 300 --price 127000 --fee 190000 --plan "AAA|2026-12-14|r0"
ai-scanner buy skip "AAA|2026-12-14|r0" --gap-up      # the open was above the band: no chasing
ai-scanner buy cancel "AAA|2026-12-14|r0" --reason "changed my mind"
```

`trade add --plan` records your real fill, links it to the plan, **prints how it deviated** (filled above the cap, on a different day, above the size limit, or no size limit was checked), and **saves the plan's stop and time exit** so the holdings monitor and alerts start protecting the position. If the fill is at or below the planned stop, the trade is still recorded but the stop is not saved: set one yourself with `plan`.

A plan that is not filled in its entry session **expires** (a day order does not carry over). Plans still open appear in the digest under "Conditional buy setups for the next session".

**Fixing a wrong fill:** `trade void ID --reason ".."` reopens the plan.

## 5d. Running it automatically (Windows Task Scheduler)

Nothing runs by itself until you register the task. The tool only **prints** the task definition; you decide whether to register it.

```powershell
ai-scanner schedule xml --out task.xml
schtasks /Create /TN "AI Stock Scanner daily run" /XML task.xml      # normal terminal, not administrator
ai-scanner schedule status                                            # is it registered?
```

The task has three triggers that all run the same safe command (`run --auto --quiet`): **daily at 15:40**, **at logon** and **on resume from sleep**. The command itself decides whether there is anything to do, so extra triggers are harmless: a second run with nothing new is a "replay" and creates nothing.

Know the limits:

- It runs **only while you are logged in** and the laptop is on or wakes. If the laptop was off at 15:40, the run happens at your next logon and is labelled **LATE** (you may have traded before the analysis).
- The 15:40 time uses the **computer's clock**, which must be Vietnam time (UTC+7). The command warns you if it is not.
- Whether the "resume from sleep" trigger fires on your laptop's Modern Standby is **not tested yet**. Logon plus the LATE label are the fallback.
- While the data source is blocked (section 8), scheduled runs will analyse stale prices and say so in the digest. Scheduling does not fix that.

**Optional second task: financial statements every Saturday at 09:00** (a missed Saturday runs when the computer is next on):

```powershell
ai-scanner schedule xml --task fundamentals --out fundamentals.xml
schtasks /Create /TN "AI Stock Scanner weekly statements" /XML fundamentals.xml
ai-scanner schedule status --task fundamentals
```

**Optional third task: re-check the filter every Saturday at 11:00**, after the statements (section 5g):

```powershell
ai-scanner schedule xml --task backtest --out backtest.xml
schtasks /Create /TN "AI Stock Scanner weekly backtest" /XML backtest.xml
```

## 5e. The screens (browser)

```powershell
ai-scanner ui --open          # then keep the terminal window open; Ctrl+C stops it
```

It opens `http://127.0.0.1:8765/board`. The address works **only on this computer**: it is not reachable from your network, and the page loads nothing from the internet (the chart library ships with the tool; see `docs/THIRD_PARTY.md`). Anything you can do here you can also do with the commands; the screens use the same checks, so a trade the command line would refuse is refused here too (the reason is shown at the top of the page).

| Screen | What it is for |
|---|---|
| **Bàn theo dõi** (`/board`) | The desk, three panes side by side. **Left:** size filter (click the gold one again for every size; by mean traded value: *Lớn* from 20 bn VND a session, *Vừa* from 2 bn, *Bé* from 0.5 bn, *Khác*), the group (folded: positions needing review, today's signals, held, buy setups, the market scan, sectors, the watchlist, data needing attention, every stock) and its names with price, change and today's signal. **Middle:** the selected stock: price, drawing tools, chart. **Right** (the button at the end of the tabs folds it away): what is known about the company, in five tabs: *Hồ sơ* (statement score, section 5i, the sector's wind, the stock against VN-Index, strong and weak points), *Tín hiệu* (its latest signals and their past results, section 5h), *Nhận xét* (comments, risk first, and the checklist C1–C7), *Kỹ thuật* (session prices, next session's ceiling and floor, technical figures), *Tài chính* (8 quarters and M01–M21: a value, or "—" with the reason, never 0). Red warnings always stay on top; the others fold into one line. The bottom line shows the age of the data and the surroundings (foreign flow, S&P 500, Brent, DXY) |
| **Tín hiệu** (`/signals`) | The same groups as a full table: venue, RS20 percentile, distance to SMA20, ATR14, 20-day median turnover, signal, x/7 and the first comment. Click a header to sort; x/7 and the comment cannot be sorted on purpose |
| **Thị trường** (`/market`) | The day at a glance, end-of-day figures only. **Left:** the four indices (60 sessions), how many names rose and fell (30 sessions), the sectors' median RS20. **Middle:** the heat map: one tile per name, larger = more traded, grouped by sector; click a tile for its chart, a sector for its names. Below it, what foreign investors bought and sold. **Right:** VN-Index volume, the movers **among liquid names only** (10 bn VND or more), your watchlist. **Bottom:** the sector table and the world: Asian and US indices, gold, oil, dollar, each with its own date. It counts only the names whose price was downloaded, and says how many. Nothing here changes the ranking or the plans |
| **Sổ của tôi › Vị thế** | What needs a look, the value and the unrealised result, every open position, and the forms to record a trade, save a stop, and enter your broker's figures. The six pages of *Sổ của tôi* have their own menu at the top |
| **› Kế hoạch mua** | Saved plans by entry session, with their status and how far the stop is below the highest entry price. Open one to read the reasons not to act, **record your fill**, or record that you skipped or cancelled |
| **› Kiểm nghiệm** | Whether the filter still works, the newest report as tables (a bar that crosses the middle line means "not proven"), its full text, and the earlier runs (section 5g) |
| **› Hộp thư** | Alerts, the important ones first, in Vietnamese with the original record folded; the latest digest at the bottom. *Đã đọc* hides an item; it never deletes it |
| **› Nhật ký** | Notes about why you acted; all trades (void a mistake with a reason, the record stays); the watchlist |
| **› Hệ thống** | One word per part that can stop the daily run (prices, session, statement key, phone, backup), what is running now (reloads every 30 seconds), backup and restore drill, the scheduler check, the settings in effect |

**Units.** The desk, *Tín hiệu* and *Thị trường* show prices in **thousand VND** (9,10 = 9.100 đồng). Buy plans, the forms and your records stay in VND.

**The chart.** It opens on three months of daily candles with EMA10 and EMA20, volume, and a strip at the bottom that is green while the close is above EMA20. The menu *Hiển thị* holds the rest: 3 months to everything, weekly candles, SMA20/50/200, RSI14, MACD, the next session's ceiling and floor. The browser remembers these choices. Dotted lines: your plan or position (entry cap, cost, stop, target); without one, two reference levels (*Mốc EMA20*, *Mốc sai*). *Lỏng / Vừa / Chặt* chooses how many signal labels are drawn (section 5h); a signal that repeats within 5 candles gets an arrow without a name. **Drawing** (the icons left of the chart): cursor, trend line (two clicks), ray to the right (two clicks), horizontal line, vertical line, eraser (click near a drawing), delete all; Esc cancels. Drawings are kept in this browser only, per ticker, and are not in the backup. After a dividend or split the prices are re-adjusted and old drawings no longer fit: delete them.

**Keys:** `/` find a ticker, `↑` `↓` previous and next name, `1` `2` `3` the three main pages.

The address holds the whole view (`/board?g=holding&t=FPT&tab=fin`), so a bookmark reopens it. The blocks in typewriter font (a plan, the digest, an alert) are the command line's own reports, mostly in English.

Good to know:

- The screens show what is on disk. They do **not** refresh prices; while the data source is blocked *Hệ thống* says so. When the prices are behind, the desk shows a red banner and every comment carries the data date.
- The desk's bottom line shows when the data source's session ends (TCBS opens one a day with the Smart OTP). Under `vnstock.session_warn_hours` (2 hours) it warns; once expired a red banner says so. Open a new session in your own terminal with `vnstock auth tcbs`: the OTP is never typed into this tool. The tool reads only whether the session is valid and when it ends, never the key; it checks at most every 5 minutes.
- Only the desk, *Tín hiệu* and *Thị trường* use a script (the chart and the keys). Without it everything else still works.
- **Restoring from a backup is not on the screen** on purpose (it replaces your records); use `ai-scanner backup restore --apply`.
- Only one person on one computer is assumed: there is no login. Do not expose the port with a public tunnel or port forwarding. To look at the screens from your own phone (view only), see [HUONG_DAN_XEM_TREN_DIEN_THOAI.md](HUONG_DAN_XEM_TREN_DIEN_THOAI.md).
- If the page says "Thiếu hoặc sai mã của biểu mẫu", the tool was restarted: reload the page and submit again.
- If port 8765 is busy, use `--port 8800` (or another free port).

## 5f. Alerts on your phone (Telegram, Zalo)

Step-by-step guide in Vietnamese: [HUONG_DAN_CANH_BAO_DIEN_THOAI.md](HUONG_DAN_CANH_BAO_DIEN_THOAI.md).

- Set up your own bot with `ai-scanner alerts setup telegram` (or `zalo`) in your own terminal. The token and chat id go to Windows Credential Manager, nowhere else.
- After each `run`, every channel that is on gets **at most one message**, also on a quiet day. No message by the evening means the run did not happen or the message could not be sent.
- A message whose first line says `[CẦN BẠN XỬ LÝ]` has stale prices or a blocked source: do not use its results.
- Detail levels: 0 counts only; 1 tickers and states; 2 (default) also close, stop and entry cap. The message also names the day's price signals: those of your held and watched names, then up to 6 names per signal, each line with its past result. Quantities, cost, P&L and equity are never sent. Levels 1 and 2 put data derived from TCBS prices on Telegram's or Zalo's servers: see `docs/THIRD_PARTY.md`.
- `alerts remind` (task `remind`, 15:00) writes only when the price source's session has ended or ends before 17:00. `alerts send` (task `send`, 16:30 and 20:00) retries messages that failed.
- The channels only send. Nothing you write to the bot is acted on.

## 5g. Backtest: does the filter work?

`ai-scanner backtest run` replays every session since October 2022 with the same code as the daily run: it picks the names the filter would have picked that evening, buys at the next open when it is not above the entry cap, sells at the open ten sessions later, and takes off fees, tax and slippage. It reads stored data only and changes no plan, alert or setting. It needs statements for at least 80% of the names (`ai-scanner fundamentals --liquid`, one night, once).

How to read the report (also on the *Kiểm nghiệm* screen):

- **Vượt trội (excess)** is the return after costs minus the average of *all* eligible names. Beating that average is what a filter is for; making money in a rising market is not proof.
- **Khoảng 95%** is the range the true excess may lie in. When it contains 0, nothing has been shown.
- **Three periods, never mixed:** *phát triển* (to 2025-10-30, where the rules were judged), *đã xem* (to 2026-11-05, already looked at in the research, so not new evidence) and *mới* (from 2026-11-06, the only new evidence; it is short for now).
- **Known limits:** past statements are the restated ones with an estimated publication date, sectors and exchanges are today's, fees are placeholders.

**Status of the method in use**, from the last 126 sessions whose plans have been sold: `ĐẠT` (the whole 95% range is above 0), `CHƯA ĐỦ BẰNG CHỨNG` (not shown either way) or `SUY GIẢM` (the whole range is below 0, or the fall from the top is more than 1.5 times the worst of the development period). The digest carries it every day; `SUY GIẢM` also shows a red banner on the desk. **The tool never changes the filter by itself.** To leave `SUY GIẢM`, both causes must end: the 95% range of the excess must reach 0 again, and the fall inside the 126-session window must be smaller than the alarm level. Only new sessions can do that. The report also compares the plans that were really made with the simulation of the same plans; a large gap means the simulation is wrong, not the market.

**What the first run said (2026-12-29).** A new score from technical, sector and financial factors (`MF-v1`) did worse than RS20 and was not adopted. RS20 itself is *not shown* to beat the average eligible stock: about the same before October 2025, clearly worse in the year after. Five risk exclusions did not raise the return or reduce the largest fall either, so the owner turned them into notes. Figures and reasons: [ADR-013](adr/ADR-013-filter-rs20-x1.md), [ADR-014](adr/ADR-014-exclusions-only-noted.md). Read the candidates as a short list to study, not as a reason to buy.

`ai-scanner backtest ml` trains seven fixed models (three ridge regressions, four small LightGBM ones) on the past of each period only and judges the best against the filter in use. It needs a separate Python environment, once: `py -3.13 -m venv .venv-research`, then `.venv-research\Scripts\pip install lightgbm numpy scipy`.

## 5h. Price signals

A label on the chart says what happened at one session's close. One label per session, the most important first.

| Label | It means |
|---|---|
| **Vượt EMA20** / **Mất EMA20** | The close crossed above / below EMA20 |
| **Vượt đỉnh 20** | The close is above every price of the 20 sessions before, with EMA10 above EMA20 |
| **Về EMA10** | In a rising trend the price fell back to EMA10 and closed higher |
| **Dưới EMA10** | The close fell below EMA10 but is still above EMA20 |
| **Bật từ đáy** | Still below EMA20: it touched the 20-session low and closed higher, in the upper part of the bar |
| **Thủng đáy bật** | The close is below the low of the latest *Bật từ đáy*: that bounce failed |
| **Tăng nóng** | The close has just gone more than 15% above EMA20 |

*Lỏng* draws all of them. *Vừa* keeps a rising signal only when the volume was 1.5 times the mean of the 20 sessions before. *Chặt* also needs EMA10 above EMA20. Falling signals are always drawn.

**A label is not a reason to buy.** `backtest run` measures each of them on HOSE with the same rules as the filter (bought at the next open, sold ten sessions later). **No signal has shown an edge.** Two rising ones were *worse* than the average eligible stock: *Bật từ đáy* (−1.2 points, 2,270 times) and *Về EMA10* with volume (−0.8 points, 1,744 times). A green label with volume looks convincing; the figures say otherwise. That is why every label is shown with its past result, and why signals enter neither the ranking nor the buy plans. Details: [ADR-015](adr/ADR-015-price-signals-describe-only.md).

`ai-scanner backtest signals --since 2015-04-01` measures the same signals before October 2022, where no rule was chosen. It needs the older prices, downloaded once (hours, resumable; needs the day's TCBS session):

```powershell
& "$HOME\.venv\Scripts\python.exe" -X utf8 scripts\backfill\backfill.py run --phase daily --tiers 0,1,2,4 --source tcbs --since 2015-01-01
```

Older rows are added only when their prices join the stored ones on the same basis; otherwise the name is refused and listed.

## 5i. The statement score and the AI paragraph

*Hồ sơ* asks ten yes/no questions about the newest statements (is it profitable, does profit grow, ROE, cash flow, debt, valuation against the sector; banks have their own ten, securities companies and insurers six). Each answer shows its figure and its quarter. A question without a figure is left out and the rest is scaled to 10; with too few there is no score. From 6 *Khá*, from 4 *Trung bình*, below *Yếu*. The thresholds are EXPERIMENTAL and **the score is not in the filter**: a filter with these figures was tested (`MF-v1`) and did worse. *Cần kiểm chứng* lists what the figures cannot settle; for banks the source has no bad-debt figures.

**AI paragraphs (off by default).** Claude can turn the answers into 3 to 5 plain sentences. Before you switch it on:

- **What leaves your computer:** the ticker, its sector and the score sentences, for held, planned, watched and scanned names. Never quantities, cost, equity or plans. The list of tickers asked for can still hint at what you follow.
- **Terms:** the sentences contain figures derived from FHSC statements. FHSC's terms do not allow distribution without written consent: see `docs/THIRD_PARTY.md`. This is your decision.
- **Anthropic keeps the requests for 30 days** (the model used requires it), and each paragraph costs money on your Console account. When the model declines a request, another Claude model may answer instead.
- **What is checked:** a paragraph with a number that was not sent, or with a word of advice, is thrown away. The reasoning is not checked: read it as a draft.

To use it: `.venv\Scripts\pip install -e ".[ai]"`, sign in from your own terminal (`ant auth login`, or set `ANTHROPIC_API_KEY`; never in the config file), set `ai.enabled: true`, then `ai-scanner ai-notes`. After that the weekly `fundamentals` run writes the missing ones, at most `ai.max_symbols` (20) at a time. A paragraph lasts until the company's figures change. They are in `data\ai_notes.json`; delete the file to remove them.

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

## 8. Data, freshness and the refresh

```powershell
ais freshness         # read-only: how current are the local prices?
ais calendar-sync     # rebuild the exchange calendar from the bars on disk
ais refresh           # try to top up prices (see below)
```

`freshness` prints, for example: *STALE. Latest bar 2026-11-05; expected session 2026-12-11; 26 session(s) behind.* It also says nothing derived from stale data may be presented as current. "Coverage" (for example 908 of 1,344 stocks) counts stocks that did not trade that day as missing, so it is not a defect rate.

`refresh` runs the price downloader in its own environment, from the source in `vnstock.source`. If it says `blocked`, the source needs you (for TCBS usually the daily OTP: `vnstock auth tcbs` in your own terminal); the last good prices are kept.

By default a refresh covers the indices, your watchlist, the names you hold, open buy plans and **every liquid name** (mean traded value of 2 billion VND or more over 20 sessions): about 215 names, **about 36 minutes**. This is what the 15:40 run reads, so its digest arrives at about 16:20. With `fundamentals.source` set it ends with four calls to FHSC for the surroundings (foreign flow of VN-Index, S&P 500, Brent, DXY); if they fail, the old figures stay with their date. If it is interrupted, the next `run --auto` (at logon or on resume) continues with the names still behind. `--symbols FPT,VCB` reads only those plus the indices and your watchlist; `--all` downloads every live stock and takes **about 4 hours**: do it at a weekend, so names that are becoming liquid are noticed. The downloader waits 10 seconds between calls on purpose.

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
account:                     # needed for a personal size limit (all four)
  equity_vnd: 1000000000
  cash_vnd: 1000000000       # settled cash you can spend
  debt_vnd: 0
  as_of: 2026-12-14          # the day you read them; older than 3 days = stale
sizing:                      # limits and costs (defaults shown; fee and tax are placeholders)
  risk_per_trade: 0.005
  fee_buy_rate: 0.0015
  fee_sell_rate: 0.0015
  tax_rate: 0.001
  max_candidates: 5
fundamentals:                # optional: quarterly financial statements (section 5b)
  source: fhsc               # your key: `vnstock keys set fhsc` in your own terminal, never here
  max_symbols: 100
  refetch_days: 7
  key_warn_days: 5
ai:                          # paragraphs written by Claude; off by default (section 5i)
  enabled: false
  max_symbols: 20
backup:
  dir: E:\Backups\ai-scanner     # another drive or a synced folder (default: data\backups, same drive)
  keep: 14
  max_age_hours: 36           # older than this = STALE in the digest
```

"R" is your risk per share: average cost minus your stop. The file may not contain secrets (keys, tokens, passwords); the tool refuses it. Environment variables starting `AIS_` override the file.

## 11. Where your data lives, and backup

| File (in `data\`) | Holds |
|---|---|
| `app_state.sqlite` | **Your records**: trades, plans, outcomes, broker snapshots, watchlist |
| `scanner.sqlite` | Run history, calendar, buy plans, alert events and delivery log, state history |
| `fundamentals.sqlite` | Financial statements, each value with the date it was first seen (written only by `scripts\fundamentals\fetch.py`) |
| `market_daily.sqlite` | Downloaded prices (2.5 million rows; can be re-downloaded, so it is **not** backed up) |

**Backups protect the first three files** (statements are included because a restated quarter cannot be read again as it was). Every normal `run` makes a verified copy (and you can run one yourself):

```powershell
ai-scanner backup now        # copy, check integrity, record hashes and row counts
ai-scanner backup status     # last copy, where, and whether a restore drill was ever done
ai-scanner backup verify     # re-check the newest copy against its recorded hashes
ai-scanner backup drill      # prove it restores: copies it to a scratch folder, opens and upgrades it there (touches nothing live)
ai-scanner backup restore    # preview only
ai-scanner backup restore --apply   # replace the live databases (the current files are moved aside, never deleted)
```

- **Choose a folder on another drive or a synced folder** (OneDrive, Google Drive, a USB disk) by setting `backup: dir:` in your settings file (section 10). Until you do, copies go to `data\backups`, which is **the same drive**: that protects against mistakes and file damage but **not against losing the disk**. The digest says so every day.
- A copy is written to a temporary folder, checked, and only then renamed; a half-finished copy is never trusted. The newest 14 copies are kept.
- **Run `backup drill` once now**, and again after any change. A backup you have never restored is a hope, not a backup. The digest reminds you until a drill has passed.
- After `restore --apply`, alert events created before the restore are not pushed to any external channel again (a safeguard for later channels); the local inbox is unaffected.
- Do not run two copies of the tool at once. Restore refuses while a run is active.

Nothing is sent anywhere: no account, no cloud, no broker login. Do not paste any vnstock key or password into the tool, a file or a chat.

## 12. Known limits

- **SQLite build** on this machine predates a fix for a rare database-corruption bug. The design (one writer per file) lowers the risk; do not run two copies of the tool writing at once.
- **Corporate actions** on holdings are not applied automatically; the desk, *Vị thế* and the digest warn when the price history of a held name was replaced after you bought it.
- **Financial statements** come from FHSC through vnstock for the key holder's own use; they are not redistributed (`docs/THIRD_PARTY.md`). Free cash flow, EV/EBITDA and interest cover cannot be computed (the lines are not published separately); bank, insurer and securities-firm statements use their own templates, so gross, operating and net margins and the current ratio are not shown for them. EPS is the source's, not restated for bonus shares; when the derived share count moves more than 2% in four quarters the tool recomputes it and says so.
- **Prices are adjusted-only** and unverified against raw prices.
- **Recorded trades use only the fee and tax you enter.** The *size limit* uses placeholder rates (0.15% each way, 0.1% sale tax) that you should replace with your broker's tariff; the sale-tax rate is unverified.
- **Buy-plan stops and sizes are experimental defaults.** The stop is a volatility rule, not a validated level; sizes assume cash is settled and no pending broker orders, and use the ICB level-2 code as the sector.
- **2 January 2026** is marked closed in the calendar from missing bars alone, not an official notice.
- **Trailing stop and default target** are experimental.
- **Phone alerts are end of day only.** They describe closing prices; nothing watches prices during the session. They need this computer to be on, logged in and online.
- **One alert per state change.** If you edit a stop and the state flips back and forth, each qualifying flip is a new alert; the same state persisting is not repeated.
- **Venue unresolved** for a ticker uses the 7% HOSE price band for the floor-lock label.

## 13. Command reference

| Command | Purpose |
|---|---|
| `run [--auto] [--quiet] [--no-backup]` | Record state changes as alerts, write the digest, deliver to the inbox, back up (`--auto` also tries a price refresh first) |
| `digest [--session D]` | Show the latest (or a given session's) digest |
| `watch add T [--note ..]` / `watch remove T` / `watch list` | The watchlist the daily run evaluates; `list` shows each ticker's latest state |
| `analyze TICKER` | Commentary and checklist C1–C7 of one stock from the latest run's snapshot, then its TÀI CHÍNH section (read-only) |
| `inbox [--all]` / `inbox ack all` / `inbox ack EVENT_ID` | Unread alerts / mark read |
| `holdings` | Status of every open position (read-only) |
| `buy list [--all]` / `buy show ID` | Open plans / one plan with its reasons |
| `buy results` | What each plan returned by its time exit, per week (small sample, not evidence) |
| `buy cancel ID` / `buy skip ID [--gap-up]` | Record that you did not buy |
| `trade add ... --plan ID` | Record a fill against a plan; saves its stop and time exit |
| `trade add --ticker T --side buy\|sell --date D --qty N --price P [--fee F] [--tax X] [--note ..]` | Record a fill |
| `trade list` / `trade void ID --reason ".."` / `trade import FILE [--dry-run]` | Review, cancel, bulk-add |
| `plan --ticker T --stop P [--target P] [--time-exit N] [--note ..]` | Save the stop and exits |
| `broker --ticker T --as-of D --qty N --sellable M` | Record the broker's figures |
| `backup now [--force]` / `status` / `verify` / `drill` | Verified copy of your records; check it; prove it restores |
| `backup restore [--apply]` | Preview, or really replace the live databases from the newest backup |
| `alerts setup\|off telegram\|zalo` / `alerts level telegram\|zalo --level N` | Switch a phone channel on or off; set how much detail it carries |
| `alerts test` / `status` / `send` / `remind` | Test message; channel state; retry waiting messages; session reminder if needed |
| `schedule xml [--task fundamentals\|backtest\|remind\|send] [--out FILE]` / `schedule status [--task ...]` | Print the Task Scheduler task for you to register / see if it is registered |
| `ui [--port N] [--open]` | Open the screens on this computer only |
| `freshness` | Price currency report |
| `calendar-sync` | Rebuild the exchange calendar |
| `fundamentals [--symbols A,B \| --liquid] [--force] [--plan]` | Read quarterly financial statements of the names of interest through the vnstock environment (needs `fundamentals.source` and your key) |
| `backtest run [--ablation]` / `backtest report` | Replay the past through the candidate filter after costs, and show the latest result (a few minutes; changes no plan, alert or setting) |
| `backtest signals [--since D]` | Measure the price signals before October 2022 (needs the older prices; printed, not stored; section 5h) |
| `ai-notes [--symbols A,B]` | Let Claude write the missing paragraphs (off by default, costs money; section 5i) |
| `backtest ml` | Train the seven registered models and judge the best against the filter in use (needs `.venv-research`; section 5g) |
| `refresh [--symbols A,B] [--all] [--rebase]` | Download newer prices through the vnstock environment (`--rebase`: accept a re-adjusted history; the old rows are archived) |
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
