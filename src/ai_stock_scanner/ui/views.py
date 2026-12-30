"""What every local screen shares: the colour tokens and CSS, the page frame, and the pieces the pages are built from (panels,
tabs, figures, forms, lines of state). Server-rendered, no external requests (fonts, scripts and images are never loaded from
anywhere). Every dynamic value goes through `esc`. Colour is never the only signal: severity is also written as a word. Wording
follows the rest of the tool: analysis only, nothing here is an order or a recommendation.
"""
from __future__ import annotations

import html
from urllib.parse import urlencode

from ai_stock_scanner.alerts.message import STATE_VI
from ai_stock_scanner.analysis import commentary as cm

NAV = [("/board", "Bàn theo dõi"), ("/signals", "Tín hiệu"), ("/market", "Thị trường")]
MINE = [("/holdings", "Vị thế"), ("/plans", "Kế hoạch mua"), ("/backtest", "Kiểm nghiệm"), ("/inbox", "Hộp thư"),
        ("/journal", "Nhật ký"), ("/system", "Hệ thống")]                   # under "Sổ của tôi"
HOLDING_VI = {"HOLD": "tiếp tục theo dõi"}                                    # the other states are in alerts/message.py
DEFAULT_TAB = "pf"                  # the desk's right panel: left out of the URL

# One dark token layer for every page (spec v3 S12). Text colours reach 4.5:1 on --surface and --bg (tests/test_ui_theme.py).
# Vietnamese market colours: up green, down red, reference yellow, ceiling purple, floor cyan; colour is never the only signal.
TOKENS = {"bg": "#0E1014", "surface": "#1A1D25", "hover": "#20242E", "line": "#262A35", "fg": "#E8EAED", "mut": "#8F97A6",
          "up": "#2EC58D", "down": "#F85A6A", "ref": "#F2B84B", "ceil": "#D47CFF", "floor": "#3CC8E6", "info": "#93A2FF", "brand": "#F2B84B",
          "on-brand": "#15110A", "link": "#9DB2FF", "sel": "#1C2029", "warn-bg": "#25200F", "bad-bg": "#2B151B", "good-bg": "#10271F"}
TEXT_TOKENS = ("fg", "mut", "up", "down", "ref", "ceil", "floor", "info", "link")      # text colours ...
BACKGROUNDS = ("bg", "surface", "hover", "sel", "warn-bg", "bad-bg", "good-bg")  # ... on every background

CSS = "html{color-scheme:dark}:root{" + ";".join(f"--{k}:{v}" for k, v in TOKENS.items()) + "}" + """
*{box-sizing:border-box}body{margin:0;font:14px/1.5 Inter,"Segoe UI",system-ui,sans-serif;color:var(--fg);background:var(--bg)}
header{background:var(--bg);border-bottom:1px solid var(--line);padding:0 1.2rem;min-height:3.4rem;display:flex;gap:.2rem 1.6rem;align-items:center;flex-wrap:wrap}
header>b{font-size:1.05rem;letter-spacing:.02em;display:flex;gap:.5rem;align-items:center}header>b svg{color:var(--brand)}
header nav{display:flex;gap:1.6rem;align-self:stretch;align-items:stretch}
header nav a{color:var(--mut);text-decoration:none;font-weight:600;display:flex;align-items:center;border-bottom:2px solid transparent;border-top:2px solid transparent;padding:.4rem 0}
header nav a:hover,header nav a.on{color:var(--fg)}header nav a.on{border-bottom-color:var(--brand)}
.menu{position:relative}.menu>summary{list-style:none;color:var(--mut);font-weight:600;white-space:nowrap}.menu>summary::-webkit-details-marker{display:none}
.menu>summary::after{content:" ▾"}.menu>summary:hover,.menu>summary.on,.menu[open]>summary{color:var(--fg)}
.menu>div{position:absolute;right:0;top:calc(100% + .4rem);z-index:9;min-width:11rem;background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:.4rem;box-shadow:0 8px 24px rgba(0,0,0,.5)}
header .menu a{display:block;color:var(--fg);text-decoration:none;padding:.3rem .6rem;border-radius:4px}header .menu a:hover{background:var(--hover)}header .menu a.on{color:var(--brand)}
.top{display:flex;gap:.2rem 1.4rem;flex-wrap:wrap;align-items:center;margin-left:auto}.top form{position:relative;margin:0}
.top input{width:15rem;padding:.4rem 2rem .4rem .8rem;background:var(--surface);border-radius:6px}.top kbd{position:absolute;right:.5rem;top:.45rem}
@media (max-width:1599px){header{column-gap:1.1rem}header nav{gap:1.1rem}.top{column-gap:1rem}.top input{width:8.5rem}}
.top button{position:absolute;left:-9999px}.top>a{color:var(--mut);text-decoration:none;font-size:1.15rem}.top>a:hover{color:var(--fg)}
kbd{font:.75rem/1.3 inherit;color:var(--mut);border:1px solid var(--line);border-radius:3px;padding:0 .35rem}
.adv{display:inline-flex;gap:.6rem;align-items:center}.adv i{display:flex;gap:2px;width:6.5rem;height:4px}.adv i span{border-radius:2px}
main{max-width:1100px;margin:1rem auto;padding:0 1rem 3rem}main.book{max-width:1280px}
.pages{display:flex;flex-wrap:wrap;gap:.35rem;margin:0 0 1rem}.pages a{padding:.4rem 1rem;border-radius:99px;color:var(--mut);text-decoration:none;font-weight:600}.pages a:hover{background:var(--surface);color:var(--fg)}.pages a.on{background:var(--hover);color:var(--fg)}
.panel{background:var(--surface);border-radius:12px;padding:1rem 1.1rem;margin:0;min-width:0}.panel>h2:first-child{margin:0 0 .6rem;font-size:1.02rem}.panel>h2+p.mut{margin:-.35rem 0 .7rem}.panel h3{margin:.4rem 0 .5rem}.panel>:last-child{margin-bottom:0}
.panel table{background:none}.panel th{background:none;font-size:.82rem}.panel tr:last-child td{border-bottom:0}.panel .scroll{overflow-x:auto}.panel>.card{background:var(--bg);margin:.4rem 0}
main.book>.panel,main.book>.grid,main.book>.kpis,main.book>.card{margin:0 0 .8rem}details.panel>summary{font-weight:600}details.panel[open]>summary{margin-bottom:.6rem}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem;align-items:start}.grid.lead{grid-template-columns:minmax(0,3fr) minmax(0,2fr)}.stack{display:grid;gap:.8rem;min-width:0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(11.5rem,1fr));gap:.8rem}.kpis>div{background:var(--surface);border-radius:12px;padding:.8rem 1.1rem}.kpis span,.kpis small{display:block;color:var(--mut)}.kpis b{font-size:1.35rem;font-variant-numeric:tabular-nums;line-height:1.5}
.tb>input{position:absolute;min-width:0;width:1px;height:1px;opacity:0}.tb>label{display:inline-block;padding:.3rem .85rem;margin:0 .15rem .6rem 0;border-radius:99px;cursor:pointer;font-weight:600;font-size:.84rem;color:var(--mut)}.tb>label:hover{color:var(--fg)}
.tb>input:checked+label{background:var(--hover);color:var(--fg)}.tb>input:focus-visible+label{outline:2px solid var(--brand)}.tb>.tp{display:none}.tp>p:first-child{margin-top:0}""" + ",".join(f".tb>input:nth-of-type({i}):checked~.tp:nth-of-type({i})" for i in range(1, 7)) + """{display:block}
.fig{display:block;width:100%;height:auto}.fig text{fill:var(--mut);font-size:10.5px;font-variant-numeric:tabular-nums}.fig .gl{stroke:var(--line);stroke-width:1}.fig .hit{fill:transparent}.fig .hit:hover{fill:rgba(255,255,255,.07)}.fig .ring{stroke:var(--surface);stroke-width:2}
.track{position:relative;height:8px;background:var(--hover);border-radius:4px;min-width:6rem}.track span{position:absolute;top:0;height:8px;border-radius:4px}.track .zero{left:50%;width:1px;background:var(--mut)}td .track{margin-top:.42rem}
.chips{display:flex;flex-wrap:wrap;gap:.45rem;margin-bottom:.8rem}.chip{display:inline-flex;align-items:center;background:var(--hover);border-radius:99px;padding:.1rem .2rem .1rem .8rem}.chip form{margin:0}.chip a{color:var(--fg);text-decoration:none}.panel .chip .row,.panel .acts .row{display:block}.chip button{border:0;border-radius:99px;padding:.15rem .55rem;color:var(--mut)}
.acts{display:flex;flex-wrap:wrap;gap:.6rem}.acts form{margin:0}
@media (max-width:899px){.grid,.grid.lead{grid-template-columns:minmax(0,1fr)}}
@media (max-width:599px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr));gap:.5rem}.kpis>div{padding:.6rem .8rem}.kpis b{font-size:1.1rem}.scroll th,.scroll .n{white-space:nowrap}}
h1{font-size:1.25rem;margin:.2rem 0 .8rem}h2{font-size:1.02rem;margin:1.3rem 0 .5rem}h3{font-size:.95rem}
.card{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:.8rem 1rem;margin:.6rem 0}
.banner{border-left:4px solid var(--ref);background:var(--warn-bg)}.banner.bad{border-left-color:var(--down);background:var(--bad-bg)}
.banner.good{border-left-color:var(--up);background:var(--good-bg)}
table{border-collapse:collapse;width:100%;background:var(--surface)}th,td{border-bottom:1px solid var(--line);padding:.35rem .55rem;text-align:left;vertical-align:top}
th{background:var(--hover);font-weight:600;color:var(--mut)}td.n,.n{text-align:right;font-variant-numeric:tabular-nums}
tr:hover td{background:var(--hover)}
.tag{display:inline-block;padding:0 .45rem;border-radius:3px;font-size:.8rem;font-weight:600;border:1px solid currentColor}
.HIGH{color:var(--down)}.MEDIUM{color:var(--ref)}.INFO,.HOLD{color:var(--up)}.mut{color:var(--mut)}
.up{color:var(--up)}.dn{color:var(--down)}.ref{color:var(--ref)}.ce{color:var(--ceil)}.fl{color:var(--floor)}
.sig{display:inline-block;padding:.05rem .65rem;border-radius:99px;font-size:.8rem;font-weight:600;white-space:nowrap;border:1px solid var(--line)}
.sig.up,.sig.up2{color:var(--up);background:var(--good-bg);border-color:#1F5A45}.sig.dn,.sig.dn2{color:var(--down);background:var(--bad-bg);border-color:#6B2A36}
.sig.ref{color:var(--ref);background:var(--warn-bg);border-color:#5C4A1C}.sig.mut{color:var(--info);background:#1A1E33;border-color:#3A4478}
.ok{color:var(--up);font-weight:600}.no{color:var(--down);font-weight:600}
code,pre{font-family:"Cascadia Mono",Consolas,monospace}
pre{white-space:pre-wrap;background:var(--bg);border:1px solid var(--line);border-radius:4px;padding:.6rem;margin:.4rem 0;font-size:13px;line-height:1.45}
form{margin:.4rem 0}.row{display:flex;gap:.7rem;flex-wrap:wrap;align-items:flex-end}.row label{display:flex;flex-direction:column;font-size:.82rem;color:var(--mut)}
input,select,textarea{font:inherit;padding:.3rem .4rem;border:1px solid var(--line);background:var(--bg);color:var(--fg);border-radius:4px;min-width:7rem}
.panel .row{display:grid;grid-template-columns:repeat(auto-fill,minmax(10rem,1fr))}.panel .row input:not([type=checkbox]),.panel .row select{width:100%;padding:.45rem .6rem;border-radius:6px}.panel .row>button{justify-self:start}.row input[type=checkbox]{flex:none;min-width:0;width:1.15rem;height:1.15rem;accent-color:var(--brand)}
textarea{width:100%;min-height:5rem}input:focus,select:focus,textarea:focus,button:focus-visible,a:focus-visible{outline:2px solid var(--brand);outline-offset:1px}
button{font:inherit;padding:.35rem .9rem;border:1px solid var(--brand);background:var(--brand);color:var(--on-brand);border-radius:4px;cursor:pointer}
button.sec{background:transparent;color:var(--fg);border-color:var(--line)}button.sec:hover{background:var(--hover)}button[aria-pressed=true]{background:var(--brand);color:var(--on-brand)}
a{color:var(--link)}details summary{cursor:pointer}small,.small{font-size:.85rem}
footer{color:var(--mut);font-size:.85rem;margin-top:2rem}
"""


LOGO = ('<svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor" aria-hidden="true"><path d="M2 10h3v6H2zM7.500 6h3v10h-3zM13 2h3v14h-3z"/></svg>')


def esc(x) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def money(v) -> str:
    return "—" if v is None else cm.vnd(v)


def board_url(g: str | None = None, t: str | None = None, s: str | None = None, d: str | None = None, x: str | None = None,
              i: str | None = None, tab: str | None = None, z: str | None = None, path: str = "/board") -> str:
    """The desk's whole state is its URL: group, ticker, sort key, direction, venue, sector, right-panel tab, size."""
    q = {k: x_ for k, x_ in (("g", g), ("t", t), ("s", s), ("d", d), ("x", x), ("i", i), ("z", z), ("tab", tab if tab != DEFAULT_TAB else None)) if x_}
    return path + "?" + urlencode(q)


def chg_class(chg) -> str:
    return "" if chg is None else "up" if chg > 0 else "dn" if chg < 0 else "ref"


def price_class(m: dict) -> str:
    """The colour class of a name's day: ceiling, floor, up, down or unchanged."""
    return "ce" if m.get("at_ceiling") else "fl" if m.get("at_floor") else chg_class(m.get("chg_1d"))


def layout(title: str, active: str, body: str, *, msg: str | None = None, level: str = "ok",
           extra_css: str = "", main_class: str = "", scripts: tuple[str, ...] = (), refresh_s: int | None = None, bar: str = "",
           footer: bool = True) -> str:
    """`bar`: more of the header (the market light and the ticker search). `footer=False`: the page prints its own disclaimer.
    `scripts` are local /static/ paths (only the board has any; its CSP allows 'self' scripts and nothing else).
    `refresh_s`: reload the page after this many seconds (a meta tag, so pages without scripts can do it)."""
    def links(items):
        return "".join(f'<a href="{h}"{" class=on" if h == active else ""}>{esc(n)}</a>' for h, n in items)
    mine = next((n for h, n in MINE if h == active), None)
    book = (f'<details class="menu"><summary{" class=on" if mine else ""}>Sổ của tôi{esc(": " + mine if mine else "")}</summary>'
            f"<div>{links(MINE)}</div></details>")
    flash = ""
    if msg:
        flash = f'<div class="card banner {"bad" if level == "err" else "good"}" role="status">{esc(msg)}</div>'
    tags = "".join(f'<script src="{esc(x)}" defer></script>' for x in scripts if x.startswith("/static/"))
    tags += f'<meta http-equiv="refresh" content="{int(refresh_s)}">' if refresh_s else ""
    sub = f'<nav class="pages" aria-label="Sổ của tôi">{links(MINE)}</nav>' if mine else ""
    main_class = main_class or ("book" if mine else "")
    cls = f' class="{esc(main_class)}"' if main_class else ""
    return (f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{esc(title)} - AI Stock Scanner</title><style>{CSS}{extra_css}</style>{tags}</head><body>"
            f'<header><b>{LOGO}AI Stock Scanner</b><nav>{links(NAV)}</nav>{bar or '<div class="top"></div>'}{book}</header><main{cls}>{sub}{flash}<h1>{esc(title)}</h1>{body}'
            + (f"<footer>{esc(cm.DISCLAIMER)} Trang này không mở ra Internet.</footer>" if footer else "") + "</main></body></html>")


def field(name: str, label: str, kind: str = "text", value="", options=None, required=False, extra="") -> str:
    req = " required" if required else ""
    if kind == "checkbox":
        return f'<label style="flex-direction:row;gap:.4rem;align-items:center"><input type="checkbox" name="{esc(name)}" value="1"> {esc(label)}</label>'
    if kind == "select":
        opts = "".join(f'<option value="{esc(v)}"{" selected" if v == value else ""}>{esc(t)}</option>' for v, t in options or [])
        wide = ' style="grid-column:span 2"' if any(len(t) > 30 for _, t in options or []) else ""      # a long choice must be readable
        return f'<label{wide}>{esc(label)}<select name="{esc(name)}"{req}>{opts}</select></label>'
    if kind == "textarea":
        return f'<label style="flex:1 1 100%;grid-column:1 / -1">{esc(label)}<textarea name="{esc(name)}" maxlength="4000"{req}>{esc(value)}</textarea></label>'
    return f'<label>{esc(label)}<input type="{kind}" name="{esc(name)}" value="{esc(value)}"{req} {extra}></label>'


def form(action: str, token: str, nxt: str, fields: list[str], button: str, *, hidden: dict | None = None, secondary: bool = False) -> str:
    hid = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in {"_token": token, "_next": nxt, **(hidden or {})}.items())
    return (f'<form method="post" action="/act/{esc(action)}" autocomplete="off">{hid}<div class="row">{"".join(fields)}'
            f'<button type="submit"{" class=sec" if secondary else ""}>{esc(button)}</button></div></form>')


def panel(title: str, body: str, note: str = "") -> str:
    """A titled block; `body` is HTML, `note` one line of plain text under the title."""
    return f'<section class="panel"><h2>{esc(title)}</h2>{f'<p class="small mut">{esc(note)}</p>' if note else ""}{body}</section>'


def tabs(name: str, items: list[tuple[str, str]]) -> str:
    """[(label, HTML)], one shown at a time: radio buttons and CSS, no script. `name` is unique on the page; at most six."""
    heads = "".join(f'<input type="radio" name="{esc(name)}" id="{esc(name)}{i}"{" checked" if not i else ""}><label for="{esc(name)}{i}">{esc(label)}</label>'
                    for i, (label, _) in enumerate(items))
    return f'<div class="tb">{heads}{"".join(f'<div class="tp">{body}</div>' for _, body in items)}</div>'


def kpis(items: list[tuple[str, str, str, str]]) -> str:
    """The figures at the top of a page: (label, value, small text, colour class)."""
    return '<div class="kpis">' + "".join(f'<div><span>{esc(label)}</span><b class="{cls}">{esc(value)}</b><small>{esc(small)}</small></div>'
                                          for label, value, small, cls in items) + "</div>"


def tag(sev: str, text: str | None = None) -> str:
    return f'<span class="tag {esc(sev)}">{esc(text or sev)}</span>'


# ------------------------------------------------------------------------------------------------ shared lines
def state_text(state: str) -> str:
    t = STATE_VI.get(state, HOLDING_VI.get(state, state))
    return t[:1].upper() + t[1:]


def backup_line(b: dict) -> str:
    drive = " Bản sao nằm cùng ổ đĩa với dữ liệu: tránh được thao tác nhầm, không tránh được hỏng ổ." if b.get("same_drive") else ""
    if b["state"] == "none":
        return "Sao lưu: CHƯA CÓ. Sổ giao dịch của bạn chỉ nằm trên ổ đĩa này. Chạy `ai-scanner backup now`." + drive
    drill = "" if (b.get("drill") or {}).get("passed") else " Chưa diễn tập khôi phục lần nào."
    if b["state"] == "stale":
        return f"Sao lưu: ĐÃ CŨ, bản đã kiểm tra gần nhất {b['at']} ({b['age_hours']:.0f} giờ trước).{drive}{drill}"
    return f"Sao lưu: bản đã kiểm tra gần nhất {b['at']}.{drive}{drill}"


def rebase_notices(items: list[dict], token: str, nxt: str) -> list[str]:
    """Held names whose price history was replaced after the oldest open lot (spec v3 A-F6-a), each with a "seen" button."""
    return [f'<div class="card banner"><b>{esc(n["ticker"])}</b>: lịch sử giá được điều chỉnh ngày {cm.vn_date(n["rebase_date"])} '
            f'(cổ tức, cổ phiếu thưởng hoặc tách cổ phiếu); giá vốn của bạn từ {cm.vn_date(n["opened_on"])} không tự điều chỉnh, '
            "nên lãi/lỗ và khoảng cách tới cắt lỗ đang so giá đã điều chỉnh với giá vốn chưa điều chỉnh. Kiểm tra sự kiện và cập nhật cắt lỗ nếu cần."
            + form("rebase_ack", token, nxt, [], "Đã xem", hidden={"ticker": n["ticker"], "date": n["rebase_date"]}, secondary=True)
            + "</div>" for n in items]


def session_line(ses: dict | None) -> str:
    """The data source's session (spec v2 F7.2) in one line; empty when the source needs none."""
    st, src = (ses or {}).get("state"), str((ses or {}).get("source") or "")
    if st in ("OK", "SOON"):
        e = ses["expires_at"]
        return (f"phiên {src.upper()} còn hiệu lực tới {e[11:16]} {e[8:10]}/{e[5:7]} (còn {cm.num(ses['hours_left'], 1)} giờ)"
                + (f". Sắp hết: mở phiên mới bằng `vnstock auth {src}` trong terminal của bạn." if st == "SOON" else "."))
    if st == "EXPIRED":
        return f"phiên {src.upper()} ĐÃ HẾT HẠN: không có giá mới cho tới khi bạn chạy `vnstock auth {src}` trong terminal của mình (OTP chỉ gõ ở đó)."
    return f"không đọc được trạng thái phiên {src.upper()} (phần còn lại vẫn chạy bình thường)." if st == "UNKNOWN" else ""


def key_line(key: dict | None) -> str:
    """The financial-statement source's key countdown (spec v3 S11a) in one line; empty when nothing expires."""
    st, src = (key or {}).get("state"), str((key or {}).get("source") or "")
    if st == "UNKNOWN":
        return f"không đọc được hạn của khóa {src.upper()} (báo cáo đã lưu vẫn dùng được)."
    if st not in ("OK", "SOON", "DUE"):
        return ""
    renew = (f" Tạo khóa mới trên trang {src.upper()} rồi lưu bằng `vnstock keys set {src}` trong terminal của bạn "
             "(không bao giờ nhập vào công cụ này hay tệp cấu hình).")
    if st == "DUE":
        return f"khóa {src.upper()} đã hết hạn ngày {cm.vn_date(key['due_on'])}: không tải được báo cáo tài chính." + renew
    return f"khóa {src.upper()} còn hạn tới {cm.vn_date(key['due_on'])} (còn {key['days_left']} ngày)." + (renew if st == "SOON" else "")
