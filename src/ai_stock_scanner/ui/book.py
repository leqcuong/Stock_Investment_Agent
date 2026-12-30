"""The pages of "Sổ của tôi": holdings, buy plans, backtest, inbox, journal, system (spec v8 F29). Vietnamese, server-rendered, no
script. Each page opens with the few figures that answer "is there something for me to do?", then the detail, then the forms. A
<pre> block is a report of the command line or the digest, shown as it is (English, except the backtest).
"""
from __future__ import annotations

import datetime as dt
from itertools import groupby
from urllib.parse import quote

from ai_stock_scanner.alerts.inbox import render_item
from ai_stock_scanner.analysis import commentary as cm
from ai_stock_scanner.analysis.signals import LEVELS, SIGNALS
from ai_stock_scanner.backtest import report, stats
from ai_stock_scanner.backtest import signals as bs
from ai_stock_scanner.backtest.monitor import TEXT as METHOD_TEXT
from ai_stock_scanner.holdings.monitor import HoldingStatus
from ai_stock_scanner.holdings.report import render_status
from ai_stock_scanner.ingest.sessions import VN_TZ
from ai_stock_scanner.plans.report import render_plan
from ai_stock_scanner.ui.views import (backup_line, board_url, chg_class, esc, field, form, key_line, kpis, money, panel, rebase_notices,
                                       session_line, state_text, tabs, tag)

PLAN_VI = {"ENTRY_SETUP": "Chờ phiên vào", "FILLED": "Đã mua", "EXPIRED": "Đã qua phiên vào", "SUPERSEDED": "Đã có bản mới hơn",
           "CANCELLED": "Đã hủy", "SKIPPED_GAP_UP": "Bỏ qua: mở cửa vượt giá vào", "SKIPPED_OTHER": "Bỏ qua (lý do khác)"}
PLAN_CLASS = {"ENTRY_SETUP": "ref", "FILLED": "up"}                             # the others are over: muted
INGEST_VI = {"completed": "xong", "partial": "xong một phần", "failed": "lỗi", "blocked": "bị chặn", "running": "đang chạy", "abandoned": "bị ngắt giữa chừng"}
FLAG_VI = {"STALE_DATA": "giá đã cũ", "NO_PLAN": "chưa lưu mức cắt lỗ", "NO_BARS": "không có giá",
           "NOT_BROKER_CONFIRMED": "số bán được chưa đối chiếu với công ty chứng khoán", "BROKER_SNAPSHOT_STALE": "số liệu công ty chứng khoán đã quá cũ",
           "BROKER_SNAPSHOT_OLDER_THAN_LAST_TRADE": "số liệu công ty chứng khoán có trước giao dịch cuối", "RECONCILIATION_GAP": "sổ và công ty chứng khoán lệch nhau",
           "FEES_INCOMPLETE": "thiếu phí/thuế: lãi/lỗ chưa trừ phí", "SESSION_DATES_UNCONFIRMED": "ngày thanh toán đi qua ngày chưa xác nhận trên lịch",
           "BLOCKED_UNSETTLED": "chưa bán được (hàng chưa về)", "NOTHING_SELLABLE": "không có cp bán được", "LOCKED_AT_FLOOR": "đóng cửa ở giá sàn",
           "STOP_NOT_BELOW_COST": "cắt lỗ không thấp hơn giá vốn: tắt quy tắc theo R", "TRAIL_UNAVAILABLE": "chưa đủ phiên để tính cắt lỗ trượt"}
SEVERITY_VI = {"HIGH": "Quan trọng", "MEDIUM": "Cần xem", "INFO": "Để biết"}
OPERATIONAL_VI = {"VNSTOCK_AUTH_REQUIRED": "Nguồn giá cần bạn đăng nhập lại (hoặc gia hạn quyền dùng): giá không được cập nhật cho tới khi xong."}
METHOD_CLASS = {"PASS": "up", "DECAY": "dn", "UNPROVEN": "ref"}
ZONES = (("development", "Phát triển", "Giai đoạn dùng để xây dựng và chấm phương pháp."),
         ("seen", "Đã xem", "Đã nhìn thấy khi thiết kế, nên không phải bằng chứng mới."),
         ("fresh", "Mới", "Các phiên sau khi chốt phương pháp: ít nhưng đáng tin nhất."))


# ------------------------------------------------------------------------------------------------ small pieces
def _day(d) -> str:
    return esc(cm.vn_date(d)) if d else "—"


def _at(stamp: str | None) -> str:
    """A stored UTC time in Vietnam time."""
    if not stamp:
        return "chưa có"
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).replace(tzinfo=dt.timezone.utc).astimezone(VN_TZ).strftime("%H:%M %d/%m/%Y")


def _pct(x: float | None, nd: int = 2, sign: bool = True) -> str:
    return "—" if x is None else cm.pct(x, nd, sign)


def _chip(text: str, cls: str) -> str:
    return f'<span class="sig {cls}">{esc(text)}</span>'


def _table(head: list[tuple[str, bool]], rows: list[str]) -> str:
    """`head`: (text, is it a number?)."""
    ths = "".join(f'<th class="n">{esc(x)}</th>' if num else f"<th>{esc(x)}</th>" for x, num in head)
    return f'<div class="scroll"><table><tr>{ths}</tr>{"".join(rows)}</table></div>'


# ------------------------------------------------------------------------------------------------ holdings
def _positions(ss: list[dict]) -> str:
    rows = []
    for s in ss:
        dist, sell, pnl = s.get("distance_to_stop_pct"), s["sellable_next_open"], s["unrealised_pct"]
        gap = "" if dist is None else f"thấp hơn giá {_pct(dist / 100, 1, False)}" if dist >= 0 else f"giá đã dưới {_pct(-dist / 100, 1, False)}"
        rows.append(
            f'<tr><td><a href="{esc(board_url("holding", s["ticker"]))}"><b>{esc(s["ticker"])}</b></a></td><td>{tag(s["severity"], state_text(s["state"]))}</td><td class="n">{money(s["quantity"])}</td>'
            f'<td class="n">{money(s["avg_cost_vnd"])}</td><td class="n">{money(s["mark_vnd"])}<br><span class="mut small">{_day(s["mark_date"])}</span></td>'
            f'<td class="n {chg_class(pnl)}">{_pct(pnl / 100) if pnl is not None else "—"}</td>'
            f'<td class="n">{money(s["stop_vnd"])}<br><span class="mut small">{gap}</span></td>'
            f'<td class="n">{money(sell)}<br><span class="mut small">{_day(s["next_open"])}</span></td>'
            f'<td class="small">{esc("; ".join(FLAG_VI.get(f, f) for f in s["flags"]))}</td></tr>')
    return _table([("Mã", False), ("Trạng thái", False), ("Số cp", True), ("Giá vốn", True), ("Giá", True), ("Lãi/lỗ", True), ("Cắt lỗ", True),
                   ("Bán được phiên tới", True), ("Ghi chú", False)], rows)


def _holding_kpis(ss: list[dict]) -> str:
    priced = [s for s in ss if s["mark_vnd"] is not None]
    value = sum(s["mark_vnd"] * s["quantity"] for s in priced)
    pnl = sum(s["unrealised_pnl_vnd"] or 0 for s in priced)
    cost, look = value - pnl, [s["ticker"] for s in ss if s["severity"] != "INFO"]
    missing = f", thiếu giá {len(ss) - len(priced)} mã" if len(priced) < len(ss) else ""
    return kpis([("Cần xem", str(len(look)), ", ".join(look[:4]) + (", ..." if len(look) > 4 else "") if look else "không có mã nào", "dn" if look else ""),
                 ("Đang nắm", f"{len(ss)} mã", "", ""),
                 ("Giá trị theo giá đóng cửa", f"{money(value)} đ" if priced else "—", "ước tính" + missing, ""),
                 ("Lãi/lỗ tạm tính", f"{'+' if pnl > 0 else ''}{money(pnl)} đ" if priced else "—", _pct(pnl / cost) if priced and cost else "", chg_class(pnl) if priced else "")])


def holdings(c: dict, token: str) -> str:
    out, nxt = [], "/holdings"
    order = {"HIGH": 0, "MEDIUM": 1, "INFO": 2}
    ss = sorted(c["statuses"], key=lambda x: (order[x["severity"]], x["ticker"]))
    if not ss:
        out.append(panel("Chưa ghi vị thế nào", "<ol><li>Mua cổ phiếu ở công ty chứng khoán xong, ghi giao dịch đã khớp vào ô bên dưới.</li><li>Lưu mức cắt lỗ của mã đó.</li>"
                         "<li>Mỗi cuối ngày, công cụ so giá đóng cửa với mức cắt lỗ và báo khi cần xem.</li></ol>"))
    else:
        out.append(_holding_kpis(ss))
        out.append(panel("Vị thế đang nắm", _positions(ss), "Ước tính theo giá đóng cửa. Lệnh bán chỉ có thể khớp ở một phiên sau, có thể ở giá xấu hơn. "
                         "Quy tắc cắt lỗ trượt và mục tiêu mặc định là EXPERIMENTAL."))
        out.append('<details class="panel"><summary>Chi tiết từng mã (tiếng Anh)</summary>' + "".join(f"<pre>{esc(render_status(HoldingStatus(**s)))}</pre>" for s in ss) + "</details>")
    out += rebase_notices(c.get("rebased") or [], token, nxt)
    for t, q in c["untracked"]:
        out.append(f'<div class="card banner">{esc(t)}: tài khoản có {money(q)} cp chưa ghi trong sổ. Ghi giao dịch ở bên dưới.</div>')

    trade = panel("Ghi giao dịch", form("trade_add", token, nxt, [
        field("ticker", "Mã", required=True, extra='maxlength="12" style="text-transform:uppercase"'),
        field("side", "Chiều", "select", "buy", [("buy", "Mua"), ("sell", "Bán")]),
        field("date", "Ngày giao dịch", "date", c["today"], required=True), field("qty", "Số cp", "number", "", required=True, extra='min="1"'),
        field("price", "Giá (VND)", "number", "", required=True, extra='min="1" placeholder="25450"'), field("fee", "Phí (VND)", "number", "", extra='min="0"'),
        field("tax", "Thuế bán (VND)", "number", "", extra='min="0"'), field("note", "Ghi chú"),
        field("allow_unknown", "Cho phép mã không có trong danh sách giá", "checkbox")], "Ghi giao dịch"),
        "Việc bạn đã thực sự làm ở công ty chứng khoán. Giá là VND mỗi cổ phiếu, viết liền (25450, không phải 25.45). Chỉ ghi phí và thuế khi xác nhận giao dịch có ghi.")
    stop = panel("Lưu mức cắt lỗ", form("plan_set", token, nxt, [
        field("ticker", "Mã", required=True, extra='maxlength="12" list="held"'),
        field("stop", "Cắt lỗ (VND)", "number", "", required=True, extra='min="1"'), field("target", "Mục tiêu (VND)", "number", "", extra='min="1"'),
        field("time_exit", "Hạn thoát (số phiên)", "number", "", extra='min="2"'), field("note", "Ghi chú")], "Lưu"), "Mục tiêu và hạn thoát có thể bỏ trống.")
    broker = panel("Số liệu trên ứng dụng của công ty chứng khoán", form("broker_set", token, nxt, [
        field("ticker", "Mã", required=True, extra='maxlength="12" list="held"'), field("as_of", "Ngày", "date", c["today"], required=True),
        field("qty", "Số cp đang có", "number", "", required=True, extra='min="0"'),
        field("sellable", "Bán được ngay", "number", "", required=True, extra='min="0"')], "Lưu số liệu"), "Giới hạn thật về số cổ phiếu bán được. Nên ghi sau mỗi lần mua.")
    held = "".join(f"<option value='{esc(t)}'>" for t in sorted({s["ticker"] for s in ss}))
    return "".join(out) + f"<div class='grid'>{trade}<div class='stack'>{stop}{broker}</div></div><datalist id='held'>{held}</datalist>"


# ------------------------------------------------------------------------------------------------ plans
def _size(plan: dict) -> str:
    pers = plan["sizing"]["personal"]
    return f"tối đa {money(pers['q_allowed'])} cp" if pers["status"] == "OK" else "0 cp" if pers["status"] == "ZERO" else "chưa tính được"


def _risk(p: dict) -> float | None:
    """How far the stop is below the highest entry price."""
    return p["stop_vnd"] / p["entry_cap_vnd"] - 1 if p["stop_vnd"] else None


def _plan_table(rows: list[tuple[dict, str]]) -> str:
    return _table([("Mã", False), ("Trạng thái", False), ("Giá vào tối đa", True), ("Cắt lỗ", True), ("Từ giá vào tới cắt lỗ", True), ("Khối lượng", True), ("", False)], [
        f'<tr><td><a href="/plan?key={esc(quote(p["plan_key"], safe=""))}"><b>{esc(p["ticker"])}</b></a></td><td>{_chip(PLAN_VI.get(st, st), PLAN_CLASS.get(st, ""))}</td>'
        f'<td class="n">{money(p["entry_cap_vnd"])}</td><td class="n">{money(p["stop_vnd"])}</td><td class="n">{_pct(_risk(p), 1)}</td><td class="n mut">{esc(_size(p))}</td>'
        f'<td class="n"><a href="{esc(board_url("all", p["ticker"]))}">Biểu đồ</a></td></tr>' for p, st in rows])


def plans(c: dict) -> str:
    rows = c["rows"]
    if not rows:
        return panel("Chưa có kế hoạch mua nào", "<p>Lượt chạy hằng ngày (<code>ai-scanner run</code>) lập kế hoạch khi có ứng viên và giá mới.</p>")
    opened, bought = [x for x in rows if x[1] == "ENTRY_SETUP"], sum(st == "FILLED" for _, st in rows)
    newest = opened[0][0]["entry_session"] if opened else None                  # newest entry session first
    now = [x for x in opened if x[0]["entry_session"] == newest]
    out = [kpis([("Phiên vào gần nhất", _day(newest), "chỉ mua khi giá không vượt mức tối đa", ""),
                 ("Đang chờ phiên đó", f"{len(now)} mã", ", ".join(p["ticker"] for p, _ in now), "ref" if now else ""),
                 ("Đã mua theo kế hoạch", str(bought), "", "up" if bought else ""), ("Đã lập", str(len(rows)), "kế hoạch gần đây nhất", "")])]
    if any("EQUITY_UNKNOWN" in " ".join(p["sizing"]["personal"].get("reasons") or []) for p, _ in now):
        out.append('<div class="card banner">Khối lượng <b>chưa tính được</b> vì bạn chưa khai vốn. Khai <code>account.equity_vnd</code>, <code>cash_vnd</code>, <code>debt_vnd</code> và '
                   "<code>as_of</code> trong tệp cấu hình (hướng dẫn, mục 10).</div>")
    for i, (session, group) in enumerate(groupby(rows, key=lambda x: x[0]["entry_session"])):
        group = list(group)
        out.append(panel(f"Phiên vào {cm.vn_date(session)}", _plan_table(group)) if not i else
                   f'<details class="panel"><summary>Phiên vào {_day(session)} · {len(group)} kế hoạch</summary>{_plan_table(group)}</details>')
    out.append(panel("Kế hoạch được lập thế nào", "<p>Lượt chạy hằng ngày (<code>ai-scanner run</code>) lập từ các ứng viên mạnh nhất (RS20), chỉ khi giá mới. Thị trường yếu thì mỗi "
                     "kế hoạch có kèm cảnh báo. Kế hoạch là thiết lập có điều kiện để cân nhắc, không phải lệnh hay khuyến nghị; kế hoạch nào cũng liệt kê lý do không nên làm.</p>"))
    return "".join(out)


def plan_detail(plan: dict, status: str, token: str, today: str) -> str:
    key, nxt = plan["plan_key"], f"/plan?key={quote(plan['plan_key'], safe='')}"
    pers = plan["sizing"]["personal"]
    out = [f'<p><a href="/plans">&larr; mọi kế hoạch</a> &nbsp; Trạng thái: <b>{esc(PLAN_VI.get(status, status))}</b> &nbsp; <a href="{esc(board_url("all", plan["ticker"]))}">Xem biểu đồ</a></p>',
           kpis([("Phiên vào", _day(plan["entry_session"]), "quá phiên này thì bỏ", ""), ("Giá vào tối đa", money(plan["entry_cap_vnd"]), "mở cửa cao hơn thì bỏ qua", ""),
                 ("Cắt lỗ", money(plan["stop_vnd"]), f"{_pct(_risk(plan), 1)} so với giá vào tối đa" if plan["stop_vnd"] else "", "dn"),
                 ("Hạn thoát", _day(plan["time_exit_session"]), f"{plan['time_exit_sessions']} phiên sau khi mua", ""), ("Khối lượng", _size(plan), "", "")]),
           '<details class="panel" open><summary>Vì sao có tên, và lý do không nên làm (tiếng Anh)</summary>' + f"<pre>{esc(render_plan(plan, status))}</pre></details>"]
    if status in ("ENTRY_SETUP", "EXPIRED"):
        out.append(panel("Ghi lần mua đã khớp", form("trade_add", token, nxt, [
            field("ticker", "Mã", value=plan["ticker"], required=True, extra="readonly"), field("side", "Chiều", "select", "buy", [("buy", "Mua")]),
            field("date", "Ngày giao dịch", "date", plan["entry_session"] if status == "ENTRY_SETUP" else today, required=True),
            field("qty", "Số cp", "number", pers["q_allowed"] if pers["status"] == "OK" and pers["q_allowed"] else "", required=True, extra='min="1"'),
            field("price", "Giá (VND)", "number", "", required=True, extra='min="1"'), field("fee", "Phí (VND)", "number", "", extra='min="0"'),
            field("note", "Ghi chú")], "Ghi lần mua", hidden={"plan": key}),
            "Chỉ khi bạn đã thực sự mua. Mức cắt lỗ và hạn thoát được lưu để theo dõi; chỗ nào khác kế hoạch được ghi vào nhật ký."))
    if status == "ENTRY_SETUP":
        out.append(panel("Không mua", form("plan_outcome", token, nxt, [
            field("action", "Chuyện gì đã xảy ra", "select", "skip_gap",
                  [("skip_gap", "Mở cửa vượt giá vào tối đa: bỏ qua, không đuổi"), ("skip", "Bỏ qua (lý do khác)"), ("cancel", "Tôi hủy")]),
            field("reason", "Lý do (không bắt buộc)")], "Ghi lại", hidden={"key": key}, secondary=True)))
    return "".join(out)


# ------------------------------------------------------------------------------------------------ backtest
def _range(e: dict, top: float) -> str:
    """The 95% range of an excess on a track with zero in the middle (`top`: the value at either end)."""
    if e["lo"] is None:
        return '<span class="mut">—</span>'
    left, right = (50 + 50 * max(-1, min(1, x / top)) for x in (e["lo"], e["hi"]))
    color = "up" if e["lo"] > 0 else "down" if e["hi"] < 0 else "ref"
    return (f'<div class="track" title="{esc(_pct(e["lo"]))} đến {esc(_pct(e["hi"]))}"><span style="left:{left:.1f}%;width:{max(right - left, 1):.1f}%;background:var(--{color})"></span>'
            '<span class="zero"></span></div>')


def _span(e: dict) -> str:
    return "—" if e["lo"] is None else f"{_pct(e['lo'])} đến {_pct(e['hi'])}"


def _top(ranges: list[dict]) -> float:
    return max([abs(x) for e in ranges if e["lo"] is not None for x in (e["lo"], e["hi"])], default=1) or 1


def _methods(d: dict) -> str:
    top, rows = _top([r["excess"] for r in d["variants"].values()]), []
    for k, r in d["variants"].items():
        e = r["excess"]
        rows.append(f'<tr><td>{esc(report.NAMES.get(k, k))}</td><td class="n {chg_class(e["mean"])}"><b>{_pct(e["mean"])}</b></td><td>{_range(e, top)}</td><td class="n small">{_span(e)}</td>'
                    f'<td class="n">{_pct(r["net"]["mean"])}</td><td class="n">{_pct(r["win_rate"], 0, False)}</td><td class="n">{_pct(r["max_drawdown"], 1)}</td>'
                    f'<td class="n">{_pct(r["total_return"], 1)}</td><td class="n">{money(sum(r["status"].get(x, 0) for x in stats.BOUGHT))}/{money(r["plans"])}</td></tr>')
    return _table([("Cách chọn", False), ("Vượt trội", True), ("Khoảng 95% (vạch giữa là 0)", False), ("", True), ("Lãi ròng", True), ("Thắng", True), ("Sụt giảm", True),
                   ("Cả kỳ", True), ("Khớp/kế hoạch", True)], rows)


def _signal_table(codes: dict) -> str:
    found = [(SIGNALS[c], c, lv, r) for c, lv in bs.COMBINATIONS if (r := codes.get(c, {}).get(lv)) is not None]
    top = _top([r["gross"] for *_, r in found])
    return _table([("Tín hiệu", False), ("Mức", False), ("Trước phí", True), ("Khoảng 95% (vạch giữa là 0)", False), ("Sau phí", True), ("Số lần", True), ("Đọc là", False)], [
        f'<tr><td>{esc(s.name)}</td><td class="mut">{esc(dict(LEVELS)[lv] if s.rising else "—")}</td><td class="n {chg_class(r["gross"]["mean"])}">{_pct(r["gross"]["mean"])}</td>'
        f'<td>{_range(r["gross"], top)}</td><td class="n">{_pct(r["net"]["mean"])}</td><td class="n">{money(r["trades"])}</td>'
        f'<td>{esc("Ít phiên, chưa đọc được" if r["net"]["n"] < bs.MIN_SESSIONS else bs.TEXT[r["label"]] if "label" in r else "")}</td></tr>' for s, _, lv, r in found])


def backtest(c: dict) -> str:
    """Is the filter still working, the newest report as tables, its full text, and the earlier runs (spec v6 F21)."""
    if not c["runs"]:
        return panel("Chưa có lần kiểm nghiệm nào", "<p>Chạy <code>ai-scanner backtest run</code> (vài phút), hoặc đăng ký lịch thứ Bảy: "
                     "<code>ai-scanner schedule xml --task backtest --out backtest.xml</code>.</p>")
    s, last = c["status"], c["runs"][0]["summary"]
    if not s:
        out = ['<div class="card banner">Phương pháp đang dùng chưa được kiểm nghiệm. Chạy <code>ai-scanner backtest run</code>.</div>']
    else:
        e, limit = s["excess"], s["drawdown_limit"]
        out = [kpis([("Phương pháp đang dùng", METHOD_TEXT[s["state"]], f"dữ liệu tới {cm.vn_date(s['data_to'])}", METHOD_CLASS[s["state"]]),
                     ("Vượt trội mỗi lần mua", _pct(e["mean"]), f"so với trung bình, {e['n']} phiên có mua", chg_class(e["mean"])),
                     ("Khoảng 95%", _span(e), "chứa số 0 là chưa chứng minh được", ""),
                     ("Sụt giảm lớn nhất", _pct(s["max_drawdown"], 1), f"mức báo động {_pct(limit, 1)}", "dn" if limit and s["max_drawdown"] < limit else "")]),
               '<p class="small mut">126 phiên gần nhất đã có kết quả. Công cụ chỉ báo, không tự đổi tham số hay phương pháp.</p>']
    out.append('<details class="panel"><summary>Cách đọc</summary><p>Mỗi phiên trong quá khứ, công cụ chọn mã đúng như hằng ngày, mua ở giá mở cửa phiên sau '
               "nếu không vượt giá vào tối đa, bán ở giá mở cửa sau 10 phiên, trừ phí, thuế và trượt giá.</p><p><b>Vượt trội</b>: lợi nhuận đó trừ mức trung "
               "bình của mọi mã đủ điều kiện. <b>Khoảng 95%</b>: khoảng mà mức vượt trội thật có thể nằm trong; chứa số 0 nghĩa là chưa chứng minh được. "
               "<b>Sụt giảm</b>: lần giảm sâu nhất từ đỉnh. <b>ĐẠT</b>: cả khoảng nằm trên 0. <b>SUY GIẢM</b>: cả khoảng nằm dưới 0, hoặc sụt giảm quá 1,5 lần mức "
               "tệ nhất ở vùng phát triển.</p></details>")
    zones = [(name, f'<p class="small mut">{note} {_day(d["from"])} đến {_day(d["to"])}, {d["sessions"]} phiên. Lợi nhuận 10 phiên trung bình: mã đủ điều kiện {_pct(d["eligible"])}, '
              f'VNINDEX {_pct(d["vnindex"])}.</p>{_methods(d)}') for z, name, note in ZONES if (d := last["zones"].get(z))]
    if zones:
        out.append(panel(f"So sánh các cách chọn, báo cáo số {c['runs'][0]['id']}", tabs("zone", zones), "Sàn HOSE, giữ 10 phiên, sau phí và trượt giá."))
    sig = last.get("signals")                                                   # absent in reports before spec v7
    if sig:
        out.append(panel("Tín hiệu giá trong quá khứ", tabs("sig", [(name, _signal_table(sig["zones"][z])) for z, name, _ in ZONES if sig["zones"].get(z)]),
                         f"Vượt trội sau 10 phiên so với trung bình. Đo {sig['combinations']} tổ hợp cùng lúc nên một tổ hợp đẹp có thể là may mắn; không tín hiệu nào sinh kế hoạch mua."))
    out.append(f'<details class="panel"><summary>Báo cáo đầy đủ dạng chữ</summary><pre style="overflow:auto">{esc(c["text"])}</pre></details>')
    rows = []
    for r in c["runs"]:
        state = (r["summary"].get("status") or {}).get("state")
        rows.append(f'<tr><td class="n">{r["id"]}</td><td>{_day(r["created_at"])}</td><td>{esc(r["method"])}</td><td>{_day(r["data_to"])}</td>'
                    f'<td>{_chip(METHOD_TEXT[state], METHOD_CLASS[state]) if state else "—"}</td><td class="n">{r["n_tried"]}</td></tr>')
    out.append(panel("Các lần kiểm nghiệm", _table([("Số", True), ("Ngày chạy", False), ("Phương pháp", False), ("Dữ liệu tới", False), ("Trạng thái", False), ("Số cấu hình đã thử", True)], rows)))
    return "".join(out)


# ------------------------------------------------------------------------------------------------ inbox
def _alert_text(i: dict) -> str:
    p = i["payload"]
    if i["type"] != "TRANSITION":
        return OPERATIONAL_VI.get(i["to"], p.get("message") or i["to"])
    figures = [f"{name} {money(p[k])}" for name, k in (("giá", "mark_vnd"), ("cắt lỗ", "stop_vnd")) if p.get(k)]
    return f"{i['ticker']}: {state_text(i['to']).lower()}" + (f" ({', '.join(figures)})" if figures else "") + "."


def inbox(c: dict, token: str) -> str:
    items = c["items"]
    urgent = sum(i["severity"] == "HIGH" and not i["acked"] for i in items)
    note = "Đang hiện mọi mục." if c["all"] else f"{len(items)} mục chưa đọc" + (f", {urgent} mục quan trọng." if urgent else ".")
    out = [f'<div class="pair" style="display:flex;gap:1rem;align-items:center;flex-wrap:wrap"><b>{note}</b> <a href="/inbox{"" if c["all"] else "?all=1"}">'
           f'{"Chỉ mục chưa đọc" if c["all"] else "Hiện cả mục đã đọc"}</a>'
           + (form("inbox_ack", token, "/inbox", [], "Đánh dấu đã đọc tất cả", hidden={"key": "all"}, secondary=True) if any(not i["acked"] for i in items) else "") + "</div>",
           '<p class="small mut">Đánh dấu đã đọc chỉ ẩn mục đó, không xóa. Trạng thái đổi lần nữa thì luôn có cảnh báo mới.</p>']
    if not items:
        out.append('<section class="panel">Không có mục nào.</section>')
    for i in items:
        out.append(f'<section class="panel"><p style="margin:0 0 .3rem">{tag(i["severity"], SEVERITY_VI.get(i["severity"]))} <span class="mut">Phiên {_day(i["session"])}'
                   f'{" · gửi trễ" if i["late"] else ""}{" · đã đọc" if i["acked"] else ""}</span></p><p style="margin:.3rem 0">{esc(_alert_text(i))}'
                   + (f' <a href="{esc(board_url("all", i["ticker"]))}">Xem biểu đồ</a>' if i["ticker"] else "") + "</p>"
                   + ("" if i["acked"] else form("inbox_ack", token, "/inbox", [], "Đã đọc", hidden={"key": i["key"]}, secondary=True))
                   + f'<details class="small"><summary class="mut">Bản ghi gốc</summary><pre>{esc(render_item(i))}</pre></details></section>')
    if c.get("digest"):
        out.append(f'<details class="panel"><summary>Bản tin cuối ngày gần nhất (phiên {_day(c["digest"]["session"])}, tiếng Anh)</summary><pre>{esc(c["digest"]["text"])}</pre></details>')
    return "".join(out)


# ------------------------------------------------------------------------------------------------ journal
def journal(c: dict, token: str) -> str:
    write = panel("Thêm ghi chú", form("note_add", token, "/journal", [
        field("session", "Phiên", "date", c["today"], required=True), field("body", "Vì sao bạn làm vậy, bạn đã thấy gì", "textarea", required=True)], "Lưu ghi chú"))
    notes = panel(f"Ghi chú ({len(c['notes'])})", "".join(f'<div class="card"><b>{_day(n["session_date"])}</b><pre>{esc(n["body"])}</pre></div>' for n in c["notes"])
                  or '<p class="mut">Chưa có ghi chú. Ghi lại lý do ngay khi mua hoặc bán giúp bạn xem lại mình đúng sai ở đâu.</p>')
    chips = "".join(f'<span class="chip"><a href="{esc(board_url("all", w))}"><b>{esc(w)}</b></a>'
                    + form("watch_remove", token, "/journal", [], "×", hidden={"ticker": w}, secondary=True).replace('<button type="submit"', f'<button type="submit" title="Bỏ {esc(w)}" aria-label="Bỏ {esc(w)}"')
                    + "</span>" for w in c["watch"])
    watch = panel(f"Danh sách theo dõi ({len(c['watch'])})", (f'<div class="chips">{chips}</div>' if chips else '<p class="mut">Danh sách trống.</p>')
                  + form("watch_add", token, "/journal", [field("ticker", "Thêm mã", required=True, extra='maxlength="12"'), field("note", "Ghi chú")], "Thêm"),
                  "Các mã luôn được tải giá. Theo dõi một mã không có nghĩa là bạn đang nắm nó.")
    rows = []
    for t in reversed(c["trades"]):
        link = c["links"].get(t["trade_id"])
        dev = "; ".join(d["code"] for d in link) if link else ""
        act = '<span class="mut">ĐÃ HỦY</span>' if t["trade_id"] in c["voided"] else "<details><summary>Hủy ghi</summary>" + form(
            "trade_void", token, "/journal", [field("reason", "Lý do", required=True)], "Hủy ghi", hidden={"trade_id": t["trade_id"]}, secondary=True) + "</details>"
        buy = t["side"].lower() == "buy"
        rows.append(f'<tr><td>{t["trade_id"]}</td><td>{_day(t["trade_date"])}</td><td>{_chip("Mua" if buy else "Bán", "up" if buy else "dn")}</td><td><b>{esc(t["ticker"])}</b></td>'
                    f'<td class="n">{money(t["quantity"])}</td><td class="n">{money(t["price_vnd"])}</td><td class="n">{money(t["fee_vnd"])}</td>'
                    f'<td class="small">{"theo kế hoạch" if link is not None else ""}{": " + esc(dev) if dev else ""}</td><td>{act}</td></tr>')
    trades = panel(f"Giao dịch ({len(rows)})", _table([("#", False), ("Ngày", False), ("Chiều", False), ("Mã", False), ("Số cp", True), ("Giá", True), ("Phí", True), ("Kế hoạch", False), ("", False)], rows)
                   if rows else '<p class="mut">Chưa ghi giao dịch nào. Ghi ở trang <a href="/holdings">Vị thế</a>.</p>')
    return f'<div class="grid lead"><div class="stack">{write}{notes}</div>{watch}</div>{trades}'


# ------------------------------------------------------------------------------------------------ system
def _minutes(s: int | None) -> str:
    h, m = divmod(round((s or 0) / 60), 60)
    return f"{h} giờ {m:02d} phút" if h else f"{m} phút"


def freshness_line(f: dict | None) -> str:
    """How old the prices are, in one line (`ingest.sessions.Freshness` as a dict; None without a price database)."""
    if not f or f.get("status") == "EMPTY":
        return "Chưa có dữ liệu giá trên máy."
    if f["status"] == "FRESH":
        return f"Giá đã cập nhật tới phiên {cm.vn_date(f['latest_bar'])}."
    return (f"Giá chưa cập nhật: mới có tới phiên {cm.vn_date(f['latest_bar'])}, cần phiên {cm.vn_date(f['expected_session'])} "
            f"(chậm {f['sessions_behind']} phiên).")


def ingest_line(ing: dict | None) -> str:
    if not ing:
        return ""
    return f"Lần tải gần nhất: {INGEST_VI.get(ing['status'], ing['status'])}" + (f" ({ing['error_code']})" if ing.get("error_code") else "") + "."


def channel_line(o: dict) -> str:
    """One phone channel (spec v4 F13.5) in one line. Never shows a token or chat id: neither is in the database."""
    if not o["on"]:
        return f"{o['title']}: tắt."
    if o["blocked"]:
        return (f"{o['title']}: ĐÃ NGẮT sau ba lần bị từ chối (sai token hoặc cuộc trò chuyện). Chạy `ai-scanner alerts setup {o['channel']}` "
                "trong terminal của bạn.")
    return (f"{o['title']}: bật, mức chi tiết {o['level']}, tin gần nhất {_at(o['last_sent'])}"
            + (f"; lỗi gần nhất {o['last_error']}" if o["last_error"] else "")
            + (f"; {o['unsent_high']} cảnh báo quan trọng chưa gửi" if o["unsent_high"] else "") + ".")


def _tasks(tasks: list[dict]) -> str:
    rows = []
    for t in tasks:
        eta = f" Còn khoảng {_minutes(t['eta_s'])} ở tốc độ này." if t.get("eta_s") else ""
        if t["kind"] == "ingest":
            what = (f"Tải giá phiên {_day(t['session'])}: xong {money(t['done'])}" + (f"/{money(t['planned'])}" if t.get("planned") else "") + " mã"
                    + (f", {money(t['failed'])} mã lỗi" if t["failed"] else "")
                    + (f", thay lịch sử {money(t['rebased'])} mã" if t["rebased"] else "")
                    + (f", từ chối thay {money(t['refused'])} mã (xem nhật ký tải)" if t["refused"] else "") + "." + eta)
        elif t["kind"] == "fundamentals":
            what = (f"Tải báo cáo tài chính: xong {money(t['done'])}/{money(t['planned'])} mã"
                    + (f", {money(t['failed'])} báo cáo lỗi" if t["failed"] else "") + "." + eta)
        else:
            what = f"Phân tích phiên {_day(t['session'])}: vị thế, ảnh chụp thị trường và kế hoạch."
        rows.append(f"<li>{what} <span class='small mut'>Bắt đầu {esc(_at(t['started_at']))}, {_minutes(t['elapsed_s'])} trước.</span></li>")
    return panel("Đang chạy", f"<ul>{''.join(rows)}</ul>", "Chỉ để xem. Trang tự tải lại mỗi 30 giây khi có việc đang chạy; lượt tải giá hoặc phân tích khác đợi lượt "
                 "này xong (tải báo cáo tài chính thì không phải đợi).") if rows else ""


def _health(c: dict) -> str:
    """One figure per thing that can stop the daily run, with its state as a word."""
    fr, ses, key, b = c["freshness"], c.get("session") or {}, c.get("key") or {}, c["backup"]
    fresh, on = bool(fr) and fr["status"] == "FRESH", [o for o in c.get("channels") or [] if o["on"]]
    cut = [o for o in on if o["blocked"]]
    items = [("Giá", "Mới" if fresh else "Cũ" if fr and fr.get("latest_bar") else "Chưa có", f"tới phiên {cm.vn_date(fr['latest_bar'])}" if fr and fr.get("latest_bar") else "", "up" if fresh else "dn")]
    if ses.get("state") in ("OK", "SOON", "EXPIRED", "UNKNOWN"):
        word, cls = {"OK": ("Đang mở", "up"), "SOON": ("Sắp hết", "ref"), "EXPIRED": ("Đã hết hạn", "dn"), "UNKNOWN": ("Chưa rõ", "ref")}[ses["state"]]
        items.append(("Phiên nguồn giá", word, f"tới {ses['expires_at'][11:16]} {ses['expires_at'][8:10]}/{ses['expires_at'][5:7]}" if ses.get("expires_at") else "", cls))
    if key.get("state") in ("OK", "SOON", "DUE"):
        items.append(("Khóa báo cáo tài chính", f"Còn {key['days_left']} ngày" if key["state"] != "DUE" else "Đã hết hạn", f"tới {cm.vn_date(key['due_on'])}",
                      {"OK": "up", "SOON": "ref", "DUE": "dn"}[key["state"]]))
    items.append(("Báo qua điện thoại", "Bị ngắt" if cut else "Bật" if on else "Tắt", ", ".join(o["title"] for o in (cut or on)), "dn" if cut else "up" if on else ""))
    items.append(("Sao lưu", {"none": "Chưa có", "stale": "Đã cũ"}.get(b["state"], "Tốt"), f"bản {b['at'][11:]} {b['at'][8:10]}/{b['at'][5:7]}" if b.get("at") else "", {"none": "dn", "stale": "ref"}.get(b["state"], "up")))
    items.append(("Đang chạy", f"{len(c['tasks'])} việc" if c.get("tasks") else "Không có gì", "", ""))
    return kpis(items)


def system(c: dict, token: str) -> str:
    fr, ses, key = c["freshness"], session_line(c.get("session")), key_line(c.get("key"))
    data = [freshness_line(fr)]
    if fr and fr.get("coverage") is not None:
        data.append(f"Có giá phiên đó: {money(fr['symbols_on_latest'])}/{money(fr['symbols_recently_active'])} mã giao dịch gần đây "
                    f"({cm.pct(fr['coverage'], 1, False)}); mã không khớp lệnh trong ngày cũng bị tính là thiếu.")
    data += [x for x in (ingest_line(c.get("last_ingest")), ses and f"Nguồn giá: {ses}", key and f"Báo cáo tài chính: {key}") if x]

    def lines(xs):
        return "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in xs) + "</ul>"
    phones, b = [channel_line(o) for o in c.get("channels") or []], c["backup"]
    drill = b.get("drill")
    left = panel("Dữ liệu", lines(data)) + panel("Báo qua điện thoại", (lines(phones) if phones else "<p>Chưa thiết lập kênh nào.</p>")
                 + '<p class="small mut">Thiết lập bằng <code>ai-scanner alerts setup telegram</code> (hoặc <code>zalo</code>) trong terminal của bạn; token chỉ gõ ở đó, không bao giờ ở đây.</p>')
    right = panel("Sao lưu", f'<p>{esc(backup_line(b))}</p><p class="small mut">Nơi lưu: {esc(c["backup_dir"])}. Diễn tập khôi phục: '
                  f'{esc("đạt " + _at(drill["at"]) if drill and drill.get("passed") else "chưa đạt lần nào")}.</p><div class="acts">'
                  + form("backup_now", token, "/system", [], "Sao lưu ngay", secondary=True) + form("backup_drill", token, "/system", [], "Diễn tập khôi phục", secondary=True)
                  + '</div><p class="small mut">Thay dữ liệu thật bằng bản sao lưu chỉ làm được từ dòng lệnh (<code>ai-scanner backup restore --apply</code>).</p>')
    right += panel("Lịch chạy", f"<p>{esc(c['scheduler'])}</p>" + form("sched_check", token, "/system", [], "Kiểm tra lịch", secondary=True)
                   + '<p class="small mut">In tác vụ bằng <code>ai-scanner schedule xml --out task.xml</code> rồi tự đăng ký.</p>')
    return (f'{_health(c)}{_tasks(c.get("tasks") or [])}<div class="grid"><div class="stack">{left}</div><div class="stack">{right}</div></div>'
            + panel("Thiết lập đang dùng", lines(c["settings_notes"])))
