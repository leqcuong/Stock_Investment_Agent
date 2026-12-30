"""The backtest report (spec v6 F19.6, F19.7): one summary dict for the run record and the screens, and its text form.

Every figure is per zone (development, seen, fresh) and never pooled across them. HOSE is the headline, HNX is given for the
main variants, UPCoM plans are only counted (ADR-009). The biases the engine cannot remove are part of the text.
"""
from __future__ import annotations

from ai_stock_scanner.analysis.market import sector_name
from ai_stock_scanner.backtest import monitor, signals
from ai_stock_scanner.backtest import stats as st
from ai_stock_scanner.backtest.engine import LIVE_VARIANT, MAIN, Data, Result

ZONES = {"development": "PHÁT TRIỂN", "seen": "ĐÃ XEM (không phải bằng chứng mới)", "fresh": "MỚI"}
NAMES = {"rs20": "RS20 + SMA20 (đang dùng)", "mf-v1": "MF-v1", "mf-no-tech": "MF bỏ nhóm kỹ thuật", "mf-no-sector": "MF bỏ nhóm ngành",
         "mf-no-fin": "MF bỏ nhóm tài chính", "mf-no-exclusions": "MF bỏ loại trừ", "mf-no-gate": "MF bỏ cổng thị trường",
         "rs20-guarded": "RS20 + loại trừ + cổng", "rs20-no-gate": "RS20 + loại trừ",
         "ml": "Học máy", "ml-no-gate": "Học máy bỏ cổng", "live-no-gate": "Đang dùng, bỏ cổng"}
CHECKS = {"excess_above_zero": "Vượt trội sau chi phí lớn hơn 0", "not_below_baseline": "Vượt trội không thấp hơn bộ lọc so sánh",
          "positive_segments": "Dương ở ít nhất 4 trên 6 đoạn", "drawdown_not_worse": "Sụt giảm lớn nhất không tệ hơn bộ lọc so sánh"}
BIASES = ("Số tài chính quá khứ là bản nguồn đã sửa lại, ngày công bố là ước lượng (60 hoặc 105 ngày sau kỳ).",
          "Phân ngành và sàn là của hôm nay; giá là giá đã điều chỉnh.",
          "Phí và thuế là mức tạm, chưa phải biểu phí thật của bạn.")


def coverage(res: Result, data: Data) -> dict:
    """How many plans of the live method had usable statements on their signal day, and the names without any."""
    plans = [(d, s) for d, names in res.picks.get(LIVE_VARIANT, {}).items() for s in names]
    known = sum(data.facts(s, d) is not None for d, s in plans)
    return {"names": len(data.stocks), "with_statements": len(data.statements), "plans": len(plans), "plans_with_statements": known,
            "without_statements": sorted(set(data.stocks) - set(data.statements))}


def build(res: Result, data: Data, fees, max_plans: int, real_plans: dict | None = None, trial: dict | None = None) -> dict:
    """`real_plans`: monitor.compare_plans, when there is a plan store to compare with. `trial`: the conclusion of ml.judge."""
    zones = {z: [d for d in res.dates if st.zone(d) == z] for z in ZONES}
    judged = [d for s in st.segments(res.dates) for d in s]
    detailed = [v for v in dict.fromkeys((*MAIN, LIVE_VARIANT)) if v in res.picks]
    zones["development"] = judged or zones["development"]              # the six segments the criteria are judged on
    out = {"first": res.dates[0], "last": res.dates[-1], "slippage": st.BASE_SLIPPAGE, "coverage": coverage(res, data), "zones": {},
           "verdict": trial["verdict"] if trial else st.verdict(res, fees, max_plans) if set(MAIN) <= set(res.picks) else None, "trial": trial,
           "status": monitor.method_status(res, fees, max_plans, LIVE_VARIANT) if LIVE_VARIANT in res.picks else None, "real_plans": real_plans,
           "signals": signals.measure(res, data, fees) if res.names else None,
           "gate": {v: st.gate_verdict(res, fees, max_plans, v, free) for v, free in (("mf-v1", "mf-no-gate"), ("rs20-guarded", "rs20-no-gate"))
                    if {v, free} <= set(res.picks)}}
    for z, days in zones.items():
        if not days:
            continue
        idx = [res.index[d] for d in days if res.index.get(d) is not None]
        base = [x for d in days if (x := res.benchmark[d].get("HOSE")) is not None]
        out["zones"][z] = {
            "from": days[0], "to": days[-1], "sessions": len(days), "vnindex": sum(idx) / len(idx) if idx else None,
            "eligible": sum(base) / len(base) if base else None,
            "variants": {v: st.summarize(res, v, "HOSE", fees, max_plans, days) for v in res.picks},
            "hnx": {v: st.summarize(res, v, "HNX", fees, max_plans, days) for v in detailed},
            "upcom_plans": {v: sum(res.trades[(d, s)]["venue"] == "UPCOM" for d in days for s in res.picks[v][d]) for v in detailed},
            "slippage": {v: {f"{x:.4f}": st.newey_west([r["excess"] for r in st.daily(res, v, "HOSE", fees, x) if r["day"] in set(days)])["mean"]
                             for x in st.SLIPPAGES} for v in detailed}}
    return out


def _num(x) -> str:
    return "n/a" if x is None else f"{x:+.3f}".replace(".", ",")


def _pct(x, nd=2) -> str:
    return "n/a" if x is None else f"{x:+.{nd}%}".replace(".", ",")


def _t(x) -> str:
    return "n/a" if x is None else f"{x:.1f}".replace(".", ",")


def render(s: dict, *, n_tried: int | None = None, backtest_id: int | None = None) -> str:
    """The report as plain Vietnamese text."""
    c = s["coverage"]
    L = [f"BACKTEST{f' số {backtest_id}' if backtest_id else ''}: {s['first']} đến {s['last']}, HOSE, giữ 10 phiên, sau phí và trượt giá "
         f"{s['slippage'] * 1e4:.0f} điểm cơ bản mỗi chiều.",
         f"Báo cáo tài chính: {c['with_statements']}/{c['names']} mã; {c['plans_with_statements']}/{c['plans']} kế hoạch của phương pháp đang dùng có số liệu."]
    if n_tried:
        L.append(f"Số cấu hình đã thử trên cùng quá khứ này: {n_tried}. Càng thử nhiều, kết quả đẹp càng dễ là may mắn.")
    m = s.get("status")
    if m:
        e = m["excess"]
        L += ["", f"TRẠNG THÁI PHƯƠNG PHÁP ({NAMES.get(m['variant'], m['variant'])}): {monitor.TEXT[m['state']]}",
              f"  {m['from'] or '?'} đến {m['to'] or '?'}: vượt trội {_pct(e['mean'])} (khoảng 95%: {_pct(e['lo'])}..{_pct(e['hi'])}, {e['n']} phiên có mua); "
              f"sụt giảm {_pct(m['max_drawdown'], 1)}, mức báo động {_pct(m['drawdown_limit'], 1)}. Công cụ không tự đổi phương pháp."]
    p = s.get("real_plans")
    if p:
        L.append(f"  So với {p['plans']} kế hoạch thật đã có kết quả: " + ("chưa có gì để so." if not p["plans"] else
                 f"{p['same_status']} trùng trạng thái khớp, lệch lợi nhuận trung bình {_pct(p['mean_gap'])}"
                 + ("." if p["ok"] else ". LỆCH LỚN: mô phỏng không mô tả đúng kế hoạch thật, cần kiểm lại.")))
    v = s["verdict"]
    if v:
        L += ["", f"KẾT LUẬN THEO TIÊU CHÍ ĐÃ CHỐT, {'HỌC MÁY' if s.get('trial') else 'MF-v1'} có đủ để thay không ({v['span'][0]} đến {v['span'][1]}): " + ("ĐẠT" if v["passed"] else "KHÔNG ĐẠT")
              if v["span"] else "KẾT LUẬN: chưa đủ dữ liệu vùng phát triển"]
        for m, c in v["by"].items():
            d = c["paired"]
            L.append(f"  {NAMES[m]} so với {NAMES[c['baseline']]}:")
            L += [f"    [{'x' if ok else ' '}] {CHECKS[k]}" for k, ok in c["checks"].items()]
            L.append("    Vượt trội từng đoạn: " + ", ".join(_pct(x) for x in c["segments"]))
            L.append(f"    Chênh lệch trên {d['n']} phiên cả hai cùng mua: {_pct(d['mean'])} (khoảng 95%: {_pct(d['lo'])}..{_pct(d['hi'])})")
    t = s.get("trial")
    if t:
        L += [f"  Hệ số tương quan hạng (Rank IC) mỗi phiên, {t['rank_ic']['difference']['n']} phiên phát triển: "
              + ", ".join(f"{n} {_num(x['mean'])} ({_num(x['lo'])}..{_num(x['hi'])})" for n, x in
                          (("mô hình", t["rank_ic"]["model"]), ("đang dùng", t["rank_ic"]["live"]), ("chênh lệch", t["rank_ic"]["difference"]))),
              f"HỌC MÁY ({t['chosen']}): " + ("ĐẠT, có thể thay điểm đang dùng." if t["passed"] else "KHÔNG ĐẠT, giữ điểm đang dùng.")]
    for k, g in s["gate"].items():
        L.append(f"  Cổng thị trường với {NAMES[k]}: " + ("GIỮ" if g["keep"] else "CHỈ CẢNH BÁO")
                 + f" (lợi nhuận ròng {_pct(g['net'])} so với {_pct(g['net_free'])}; sụt giảm {_pct(g['drawdown'], 1)} so với {_pct(g['drawdown_free'], 1)})")
    for z, d in s["zones"].items():
        L += ["", f"{ZONES[z]}: {d['from']} đến {d['to']}, {d['sessions']} phiên. Lợi nhuận 10 phiên trung bình: mã đủ điều kiện "
              f"{_pct(d['eligible'])}, VNINDEX {_pct(d['vnindex'])}.",
              f"  {'Cách chọn':<28}{'vượt trội':>10}{'t':>6}{'khoảng 95%':>18}{'ròng':>9}{'thắng':>8}{'sụt giảm':>10}{'cả kỳ':>9}{'khớp/kế hoạch':>15}"]
        for k, r in d["variants"].items():
            e = r["excess"]
            band = "n/a" if e["lo"] is None else f"{_pct(e['lo'])}..{_pct(e['hi'])}"
            bought = sum(r["status"].get(x, 0) for x in st.BOUGHT)
            win = "n/a" if r["win_rate"] is None else f"{r['win_rate']:.0%}"
            L.append(f"  {NAMES.get(k, k):<28}{_pct(e['mean']):>10}{_t(e['t']):>6}{band:>18}{_pct(r['net']['mean']):>9}{win:>8}"
                     f"{_pct(r['max_drawdown'], 1):>10}{_pct(r['total_return'], 1):>9}{f'{bought}/' + str(r['plans']):>15}")
        for k in d["slippage"]:
            r = d["variants"][k]
            L.append(f"  {NAMES[k]}: theo trượt giá " + ", ".join(f"{float(x) * 1e4:.0f} điểm {_pct(m)}" for x, m in d["slippage"][k].items())
                     + f"; HNX {_pct(d['hnx'][k]['excess']['mean'])} ({d['hnx'][k]['excess']['n']} phiên); UPCoM {d['upcom_plans'][k]} kế hoạch, không tính")
            L.append("    theo năm: " + ", ".join(f"{y} {_pct(x['mean'])}" for y, x in r["by_year"].items())
                     + "; theo thị trường: " + ", ".join(f"{y} {_pct(x['mean'])} ({x['n']})" for y, x in r["by_state"].items()))
            top = sorted(r["by_sector"].items(), key=lambda x: -x[1]["n"])[:5]
            L.append("    ngành mua nhiều nhất (ròng): " + ", ".join(f"{sector_name(y)} {_pct(x['mean_net'])} ({x['n']})" for y, x in top))
    if s.get("signals"):                                               # absent in reports before spec v7
        L += signals.render(s["signals"])
    return "\n".join(L + ["", "Giới hạn: " + " ".join(BIASES), "Kết quả quá khứ, không phải dự báo hay khuyến nghị."])
