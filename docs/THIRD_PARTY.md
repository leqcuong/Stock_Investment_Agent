# Third-party files shipped with the tool

Only one third-party file is shipped. It is served by the local screens from `127.0.0.1` and never loaded from the network.

| File | Version | Licence | SHA-256 |
|---|---|---|---|
| `src/ai_stock_scanner/ui/static/lightweight-charts.standalone.production.js` | TradingView Lightweight Charts™ 5.4.0 | Apache-2.0 (`LICENSE-lightweight-charts.txt` next to it) | `c46c8cf0ece6dbb2c827220ac3c4f530b839766b3f87ec604c6e4a4587f48cbd` |

Origin: the npm package `lightweight-charts@5.4.0` (`dist/lightweight-charts.standalone.production.js`). The tarball's SHA-512 was checked against the npm registry's `integrity` value before the file was copied.

The script makes no network request of its own (no `fetch`, XHR, `eval`). Its only web address is the attribution link to tradingview.com, shown as the small logo on each chart (`attributionLogo`, kept on as the licence's attribution notice asks).

Attribution: TradingView Lightweight Charts™, Copyright (c) 2026 TradingView, Inc.

To update: download the new tarball from the npm registry, check its integrity value, copy the standalone production file, and update the version and SHA-256 above. `tests/test_board.py` checks that the hash in this file matches the shipped file.

# Data used under the account holder's own terms

The tool ships no market data. It reads data the owner fetches with their own credentials through vnstock (generation 6):

| Source | What | Terms that apply |
|---|---|---|
| TCBS | Daily prices (`refresh`), with the owner's daily Smart OTP session | TCBS terms of use; the data is for the account holder's own use |
| FHSC Open API | Quarterly financial statements, annual ratios and corporate events (`fundamentals`); the foreign flow of VN-Index, and 11 world figures: Asian and US indices, gold, oil, DXY (`refresh`), with the owner's API key (`vnstock keys set fhsc`) | FHSC website and Open API terms (https://fhsc.com.vn/chinh-sach-su-dung-cua-website-fhsc, as summarised by vnstock on 2026-10-28): information only, accuracy and timeliness not guaranteed; no distribution, copying, re-publication, derivative products or commercial use without FHSC's written consent; every request made with the key counts as the key holder's own |

Consequences for this tool: the statements stay in `data\fundamentals.sqlite` on this computer and in its backups; the screens are served to this computer only (127.0.0.1); nothing is published or shared. **Two exceptions, both off by default.** (1) If you switch on a phone channel (`ai-scanner alerts setup`), a daily message goes to your own Telegram or Zalo bot and is stored on that provider's servers. At detail level 1 or 2 it contains states and closing prices derived from TCBS data. TCBS iFlash terms 3(c) forbid giving such data, also processed, to third parties without written approval; the owner chose level 2 for personal use on 2026-12-28 and has asked TCBS (ADR-012). Use level 0 or switch the channel off if TCBS refuses. That message never contains FHSC data. (2) If you set `ai.enabled: true`, `ai-notes` sends the ticker, its sector and the sentences of the statement score to Anthropic, which keeps them for 30 days. Those sentences contain **figures derived from FHSC statements**, and FHSC's terms forbid distribution without written consent: ask FHSC, or accept that risk yourself, before switching it on. No holding, cost, equity, plan or owner data is sent. Do not copy the database, screenshots of the *Tài chính* tab or exports of it to other people. The Secret Key that FHSC issues with the API key is for accounts and orders and is never used, read or stored by this tool.
