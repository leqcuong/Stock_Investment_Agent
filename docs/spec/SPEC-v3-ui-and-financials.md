# SPEC v3 — Giao diện tối kiểu bảng điện (tham khảo prototype), báo cáo tài chính FHSC (S11) và dọn code (S13)

- **Trạng thái:** Đề xuất 25/12/2026, chờ chủ dự án duyệt. Chưa sửa dòng code nào.
- **Đầu vào:**
  - `temp_file/c_t_k_thu_t_web_local_fireant_stock_dashboard.md`;
  - `temp_file/fireant_local_stock_dashboard_prototype.html` (chỉ để tham khảo, không phải hướng dẫn);
  - spec v2 F5, F6;
  - nghiên cứu R07 (M01–M21);
  - ADR-008;
  - dữ liệu FHSC đo thật ngày 25/12/2026.
- **Nhóm:** Phó giám đốc dự án, Người dùng, BA, Tech lead, PO, chuyên gia Tài chính, Giao dịch, Rủi ro.

## 1. Kết luận của nhóm

| Vai trò | Ý kiến chính |
|---|---|
| Phó GĐ dự án | Làm theo thứ tự: S11a (nhắc khoá, cảnh báo rebase) → S11b (tải BCTC) → S12 (giao diện) → S11c (tab Tài chính) → S13 (dọn code). Mỗi lát cắt chạy được riêng và có test. Không đổi kiến trúc. |
| Người dùng | Muốn bảng tối, chữ nhỏ và số thẳng cột như bảng điện. Một màn hình phải có: chỉ số, mã đang xem, biểu đồ, danh sách bên trái, thị trường bên phải. Tab Tài chính nằm ngay dưới biểu đồ. |
| BA | Prototype là ứng dụng real-time (Next.js, FastAPI, Tailwind CDN, Google Fonts, sổ lệnh, tin tức). Sản phẩm của mình là công cụ **cuối ngày**, không tải gì từ internet, có CSP chặt. Vì vậy chỉ lấy **bố cục, palette và các widget có dữ liệu thật**; xem bảng 3.2. |
| Tech lead | Giữ server-render, `views.py` / `board.py`, và một script duy nhất là `board.js`. Không Tailwind, không font tải về, không thêm thư viện. BCTC tải bằng script chạy trong môi trường vnstock, giống cách `backfill.py` đang làm. App chỉ đọc. |
| PO | Giá trị nằm ở 3 thứ: (1) liếc một lần thấy đủ, (2) tab Tài chính có số thật, ghi kỳ và ngày lấy, (3) nhắc khoá FHSC trước khi hết hạn. |
| Tài chính | Tự tính M01–M21 từ báo cáo, không lấy P/E của FHSC: tỷ số theo quý của FHSC thiếu PE/EPS/ROE, và đơn vị lẫn lộn (`net_margin` tính theo %, `debt_to_assets` là phân số). Không bao giờ hiện 0 thay cho dữ liệu thiếu. Ngân hàng không có biên lợi nhuận gộp. |
| Giao dịch | Nhóm Movers chỉ tính trên mã thanh khoản (≥ 10 tỷ), để không bị mã bé tăng trần lấp đầy. Header của mã ghi rõ trần/sàn là của **phiên tới**. |
| Rủi ro | BCTC **không** vào xếp hạng hay checklist (F5.3, ADR-008). Gắn cờ P/E khi mã có rebase sau kỳ báo cáo, vì EPS có thể chưa điều chỉnh. Khoá FHSC hết hạn thì trạng thái `blocked` và dữ liệu cũ giữ nguyên. Điều khoản FHSC cấm phân phối lại: dữ liệu chỉ dùng trên 127.0.0.1. |

## 2. Hiện trạng (đã kiểm tra)

- **Khoá FHSC:**
  - API Key được cất vào Windows keyring (`fhsc/default/api_key`) và ghi ngày cất 25/12/2026.
  - `vnstock keys check fhsc` trả HTTP 200. Hạn 30 ngày, tới **24/01/2027**.
  - Secret Key không được đọc và không được cất: FHSC Tier 1 chỉ dùng header `X-FH-APIKEY`; Secret dành cho Tier 2 (tài khoản, lệnh).
  - **Giả định:** khoá được tạo hôm nay. Nếu tạo sớm hơn, hạn thật sẽ sớm hơn.
- **Dữ liệu FHSC thực tế:**
  - `Fundamental("fhsc").equity(sym)` có 3 báo cáo theo quý, từ 2013-Q1 tới 2026-Q3 (55 kỳ), dạng long (`period, id, name, level, unit, value`), đơn vị VND.
  - Mã dòng trùng với taxonomy R07: `IS_NET_REVENUE`, `IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY`, `IS_BASIC_EARNINGS_PER_SHARE`, `BS_EQUITY`, `BS_TOTAL_ASSETS`, `CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES`…
  - Mỗi báo cáo mất **20–26 giây**: lấy toàn bộ lịch sử, giới hạn 0,6 request/giây, không chọn được khoảng thời gian.
  - `ratio(period="annual")` mất khoảng 5 giây và có `dividend_yield`. `ratio(period="quarterly")` thiếu PE/EPS/ROE.
  - Báo cáo của ngân hàng (VCB) có mẫu riêng, gồm 16 dòng KQKD.
  - `df.attrs` có `company_type`, `retrieved_at`, `identities` (cảnh báo đẳng thức VAS) và `envelope_sha256`.
- **Giao diện hiện tại:** nền sáng (`views.CSS`), Board gồm 2 cột (nhóm | danh sách + chi tiết); biểu đồ Lightweight Charts 5.4.0 được vendor sẵn; CSP chỉ cho script `'self'` trên `/board`.
- **Rủi ro cần xử lý ngay:** `temp_file/` **không** có trong `.gitignore`, mà `temp_file/fhsc_key.txt` chứa cả API Key lẫn Secret Key.

## 3. S12 — Giao diện (tham khảo prototype, không sao chép)

### 3.1 Nguyên tắc

- Không có tên, logo hay asset của FireAnt ở bất cứ đâu. Chỉ lấy bố cục và quy ước màu chung của thị trường Việt Nam.
- Không tải tài nguyên ngoài. Font dùng `Inter, "Segoe UI", system-ui`; số dùng `font-variant-numeric: tabular-nums`; mã dùng `"Cascadia Mono", Consolas`.
- CSP giữ nguyên. Trang vẫn hoạt động khi không có JS, trừ biểu đồ. Mọi trạng thái nằm trên URL (`?g=&t=&tab=…`).
- Lớp **token CSS** dùng chung cho mọi trang:

  | Token | Giá trị |
  |---|---|
  | `--bg` | `#0B0E14` |
  | `--surface` | `#131722` |
  | `--hover` | `#1E222D` |
  | `--line` | `#2A2E39` |
  | `--fg` | `#E2E8F0` |
  | `--mut` | `#848E9C` |
  | `--up` | xanh |
  | `--down` | đỏ |
  | `--ref` | vàng |
  | `--ceil` | tím |
  | `--floor` | xanh lơ |
  | `--brand` | `#2962FF` |

  Màu chữ phải đạt độ tương phản **≥ 4,5:1** trên `--surface`. Có test tự tính; nếu đỏ hoặc tím không đạt thì làm sáng màu lên.

### 3.2 Phần lấy và phần bỏ của prototype

| Thành phần prototype | Quyết định | Dữ liệu của mình |
|---|---|---|
| Thanh trên: tìm mã, trạng thái | **Lấy.** Ô tìm là form GET (đã có). Thay "Realtime" bằng "Giá ngày dd/mm · Phiên TCBS tới HH:MM" | snapshot, `session_status` |
| 4 thẻ chỉ số + sparkline | **Lấy.** Sparkline 30 phiên là SVG do server vẽ | `index_strip` + chuỗi giá đóng cửa |
| Thanh độ rộng Tăng / Đứng / Giảm | **Lấy**, đếm theo phiên cuối trong snapshot | thêm `market.day_breadth` |
| Cột trái: watchlist / danh mục | **Lấy.** Gồm các nhóm hiện có (nhóm Theo dõi, Vị thế đang nắm có lãi/lỗ tạm tính từ sổ lệnh) và danh sách nhóm đang chọn | `group_rows` |
| Header mã: giá, thay đổi, TC / trần / sàn, cao / thấp, KL, GT | **Lấy.** Ghi "trần / sàn **phiên tới**" | thêm `open, high, low, value_vnd` vào metrics |
| Biểu đồ: khung thời gian, MA, RSI/MACD, legend OHLCV khi rê chuột | **Lấy.** Khung D, và **W** nếu gộp tuần ở server (`chart.payload`); bật/tắt SMA20/50/200; legend OHLCV | `board.js` |
| Tab Tổng quan (52 tuần, chỉ số chính) | **Lấy** | thêm `hi_52w, lo_52w`; sau S11 thêm P/E, P/B, EPS, ROE |
| Tab Sổ lệnh / băng giao dịch | **Bỏ**: không có dữ liệu trong phiên, công cụ chạy cuối ngày | — |
| Tab Tài chính (biểu đồ cột 4 quý + bảng) | **Lấy, mở rộng thành 8 quý** (S11c) | `fundamentals.sqlite` |
| Tab Nhận xét và 7 tiêu chí | **Giữ** (đã có, chuyển thành một tab) | snapshot |
| Cột phải: Top tăng / giảm / KL / Khối ngoại | **Lấy Tăng, Giảm, GTGD.** Bỏ khối ngoại vì không có nguồn | thêm `market.movers` (top 10, chỉ mã thanh khoản) |
| Cột phải: hiệu suất ngành | **Lấy.** Thanh RS20 trung vị lấy từ `market.sectors` (đã có) | — |
| Tin tức và sự kiện | **Bỏ**: không có nguồn (FHSC không mở tin toàn văn) | — |
| Modal thêm vị thế, polling 15 giây, chế độ mock | **Bỏ.** Ghi giao dịch vẫn ở trang Holdings; dữ liệu cuối ngày; đã có `demo` | — |

### 3.3 Bố cục Board

```
┌ thanh trên: tìm mã · Giá ngày 24/12 (mới) · Quét: Có ứng viên · Phiên TCBS tới 09:30 26/12 ┐
├ [VNINDEX ▁▂▃▅ 1.285,4 +0,8%] [VN30 …] [HNX …] [UPCOM …]   Tăng 280 ▕████▏ Đứng 60 ▕█▏ Giảm 140 ┤
├──────────────┬─────────────────────────────────────────────┬────────────────────────┤
│ Nhóm (đã có) │ FPT HOSE · Công nghệ  134.500 ▲ +1,89%        │ Movers [Tăng][Giảm][GT] │
│ + danh sách  │ TC · Trần/Sàn phiên tới · Cao/Thấp · KL · GT  │ Ngành (RS20 trung vị)  │
│ nhóm đang    │ [3T 6T 1N 3N Tất cả] [D W] [SMA20 50 200] [RSI][MACD] │                  │
│ chọn         │ biểu đồ + legend OHLCV                        │                        │
│ (cuộn được)  │ [Tổng quan][Tài chính][Nhận xét & 7 tiêu chí] │                        │
└──────────────┴─────────────────────────────────────────────┴────────────────────────┘
```

Dưới 1200 px, cột phải xuống dưới. Dưới 800 px, các cột xếp chồng.

### 3.4 File sẽ sửa (S12)

| File | Thay đổi |
|---|---|
| `ui/views.py` | Lớp token CSS và theme tối cho mọi trang. Cấu trúc các trang khác giữ nguyên. |
| `ui/board.py` | Lưới 3 cột, thẻ chỉ số kèm sparkline SVG, thanh độ rộng, header mã, tab (`tab=`), cột phải (movers, ngành) |
| `ui/static/board.js` | Legend OHLCV khi rê chuột, nút bật/tắt SMA, nút D/W, màu nến lấy từ token |
| `ui/app.py` | Đọc tham số `tab`, truyền movers / breadth / sparkline vào board. `/api/bars?w=1` (gộp tuần). |
| `analysis/features.py` | Thêm vào metrics: `open, high, low, value_vnd, hi_52w, lo_52w` |
| `analysis/market.py`, `analysis/snapshot.py` | `day_breadth`, `movers` (chỉ mã thanh khoản), chuỗi giá đóng cửa 30 phiên của chỉ số |
| `analysis/chart.py` | `weekly(days)` gộp nến tuần |
| `tests/test_board.py`, `tests/test_ui_theme.py` (mới) | Xem mục 6 |

## 4. S11 — Báo cáo tài chính FHSC, nhắc khoá, cảnh báo rebase

### 4.1 S11a — nhắc khoá FHSC (F5.4) và cảnh báo rebase với mã đang nắm (F6.1)

- Bộ dò `session_status` lấy thêm `_oapi.key_rotation("fhsc")`, chỉ gồm `days_left` và `due_on`, không đọc khoá. Trang System và bản tin nhắc khi còn ≤ 5 ngày (`vnstock.key_warn_days: 5`, EXPERIMENTAL).
- Với mã đang nắm có `rebase` sau lô mua cũ nhất và chưa được xác nhận:
  - Board và Holdings hiện băng: "Lịch sử giá được điều chỉnh ngày …, giá vốn của bạn không tự điều chỉnh", kèm nút **Đã xem**.
  - Xác nhận lưu vào bảng `rebase_ack(symbol, rebase_date, acked_at)` trong app_state (APP_STATE mới, chỉ ghi thêm). Băng biến mất khi có xác nhận đúng ngày rebase đó (A-F6-a).
- F6.2 (sự kiện doanh nghiệp, cần D2) **ngoài phạm vi**.

### 4.2 S11b — Tải BCTC (F5.1)

- **Script mới `scripts/fundamentals/fetch.py`** chạy trong môi trường vnstock: `vnstock` 6 cùng sqlite3, theo phong cách của `backfill.py`.
- Ghi vào file mới **`data/fundamentals.sqlite`**, tách khỏi `market_daily.sqlite` để `--rebase` và backfill không đụng tới. Bảng:
  - `fin_fetch(fetch_id PK, symbol, statement CHECK IN ('IS','BS','CF','RATIO_Y'), status CHECK IN ('done','failed','blocked'), error_code, company_type, latest_period, n_periods, envelope_sha256, retrieved_at)`
  - `fin_line(symbol, statement, period, line_id, value REAL NULL, unit, fetch_id, first_seen_at, PRIMARY KEY(symbol, statement, period, line_id, fetch_id))`. Chỉ ghi khi giá trị khác lần lưu trước, theo `known_from_basis='first_observed'`. Nhờ vậy giữ được các lần **sửa số** của doanh nghiệp, đúng điểm 4 của ADR-008.
  - Có trigger bất biến, giống các bảng append-only khác.
- **Phạm vi mỗi lần chạy:**
  - mã đang nắm, đang theo dõi, có kế hoạch mở, và Ứng viên / Gần đạt của snapshot mới nhất;
  - tối đa `--max 50` mã;
  - bỏ qua mã đã lấy thành công trong vòng 7 ngày.
  - Mỗi mã cần 3 báo cáo quý và tỷ số năm, khoảng 75 giây, nên **50 mã mất khoảng 1 giờ**.
  - **Không** lấy báo cáo năm: KQKD năm có thể dựng từ 4 quý cho M01; báo cáo năm kiểm toán để sau.
- **Lệnh mới `ai-scanner fundamentals [--symbols …] [--max 50]`:**
  - chạy subprocess giống `refresh`;
  - ghi `analysis_run(kind='fundamentals')`, nên trang "Running now" tự hiện tiến độ (thêm `kind` vào CHECK, SCANNER_V8);
  - chạy tách khỏi lần chạy 15:40;
  - có thể lên lịch hằng tuần (thứ Bảy), tuỳ D-S11-2.
- **Lỗi:**
  - `AuthError` thì `blocked (AUTH_KEY_EXPIRED / AUTH_REFUSED)`, dừng ngay và giữ dữ liệu cũ (A-F5-d);
  - `RateLimitError` thì chờ rồi tiếp tục;
  - lỗi khác thì `failed` cho mã đó và chạy tiếp mã sau.
- **Backup:** đưa `fundamentals.sqlite` vào `backup now`, vì dữ liệu `first_observed` không tải lại được.

### 4.3 S11c — Chỉ số và tab Tài chính (F5.2, F5.3)

- **Module mới `analysis/fundamentals.py`** (stdlib, chỉ đọc): hàm `metrics(conn, symbol, close_kvnd, rebased_on)` trả về M01–M21, mỗi chỉ số có `value | None`, `reason`, `period`, `retrieved_at`.

| Chỉ số | Cách tính và mã lý do (theo R07, cập nhật cho FHSC) |
|---|---|
| M01–M05 | Tăng trưởng doanh thu và lợi nhuận cùng kỳ; các biên lợi nhuận. Lý do: `NO_PRIOR`, `NEG_BASE`. M04 ghi rõ "gồm thu nhập tài chính, không phải EBIT". |
| M06–M07 | ROE và ROA TTM trên số dư bình quân 5 kỳ. M06 ghi "LN cổ đông mẹ / tổng vốn chủ" (`BASIS_UNKNOWN`). Lý do: `NEG_EQUITY`. |
| M08–M13 | Theo R07; đủ dữ liệu vì có 55 kỳ. |
| M14 EPS TTM | Tổng 4 quý `IS_BASIC_EARNINGS_PER_SHARE`. Nếu số cổ phiếu suy ra (M16) đổi quá 2% trong 4 quý thì gắn `SHARE_COUNT_CHANGED` và tính lại bằng LN mẹ TTM / số cổ phiếu mới nhất (`DERIVED`). |
| M15 P/E | Giá đóng cửa (nghìn đồng) × 1.000 / EPS TTM (VND); chỉ tại ngày gần nhất (A-F5-c). EPS ≤ 0 thì `NOT_MEANINGFUL` (A-F5-a). Rebase sau ngày cuối kỳ thì gắn `CA_AFTER_PERIOD`, vẫn hiện số. |
| M16–M17 | Theo R07; có nhãn `DERIVED`. |
| M18–M20 | `MISSING_LINE`: FHSC cũng chỉ có 7 dòng lưu chuyển tiền và không tách lãi vay. |
| M21 | `dividend_yield` của tỷ số năm FHSC, ghi rõ "theo giá cuối năm tài chính (nguồn)". Trước đây là `NOT_AVAILABLE_YET`. |
| Ngân hàng, bảo hiểm, chứng khoán (`company_type`) | M03, M04, M05, M08, M09 là `NOT_COMPUTABLE_SECTOR` (A-F5-b). Giữ tăng trưởng LN, ROE, ROA, P/E, P/B theo bảng §5.3 của R07. **Giả định:** dòng 106 của R07 mâu thuẫn với bảng §5.3; theo bảng. |

- **Tab "Tài chính" trên Board:**
  - nhãn "Kỳ Q3/2026, lấy ngày dd/mm/yyyy";
  - biểu đồ cột doanh thu và LN mẹ 8 quý, SVG do server vẽ;
  - bảng M01–M21 có giá trị hoặc mã lý do; **không bao giờ hiện 0 thay cho dữ liệu thiếu**;
  - ghi chú điều khoản FHSC và "không dùng để xếp hạng".
- **`ai-scanner analyze`:** thêm mục TÀI CHÍNH.
- **Khối nhận xét "Tài chính"** (F01–F04, chỉ mô tả, đã kiểm tra không có từ cấm):
  - F01: kỳ và ngày lấy;
  - F02: tăng trưởng LN cùng kỳ, gồm "chuyển lãi" và "chuyển lỗ";
  - F03: vốn chủ âm;
  - F04: báo cáo cũ hơn 120 ngày sau cuối kỳ.
- Không vào checklist, xếp hạng hay fingerprint của run (F5.3).
- Nhận xét F01–F04 được tính khi xem, từ `fundamentals.sqlite`, không lưu trong snapshot. **Giả định:** nhờ vậy dữ liệu BCTC không tạo vintage mới cho lần chạy hằng ngày.

### 4.4 File sẽ sửa (S11)

| File | Lát cắt | Thay đổi |
|---|---|---|
| `scripts/fundamentals/fetch.py` (mới) | b | Tải và ghi `fundamentals.sqlite` |
| `ingest/fundamentals.py` (mới) | b | Chọn phạm vi mã, chạy subprocess, ghi `analysis_run` |
| `storage/schema.py` | a, b | APP_STATE `rebase_ack`; SCANNER_V8 kind `fundamentals` |
| `config.py`, `configs/example.yaml` | a, b | `vnstock.key_warn_days`, `fundamentals.max_symbols`, `fundamentals.refetch_days` |
| `ingest/refresh.py` | a | Bộ dò lấy thêm hạn khoá |
| `analysis/fundamentals.py` (mới) | c | M01–M21 và mã lý do |
| `analysis/commentary.py` | c | F01–F04 (render khi xem) |
| `ui/board.py`, `ui/app.py`, `ui/views.py` | a, c | Băng rebase kèm nút Đã xem; tab Tài chính; nhắc khoá trên System |
| `alerts/digest.py` | a | Dòng nhắc khoá FHSC |
| `backup/service.py` | b | Thêm `fundamentals.sqlite` |
| `cli.py` | b, c | Lệnh `fundamentals`; mục TÀI CHÍNH trong `analyze` |
| `tests/test_fundamentals.py` (mới), `tests/test_fetch_fundamentals.py` (mới, môi trường vnstock, nguồn giả lập) | a–c | Xem mục 6 |
| `docs/USER_MANUAL.md`, `docs/THIRD_PARTY.md` (điều khoản FHSC) | a–c | — |

## 5. S13 — Dọn code (kết quả review của nhóm)

| # | Phát hiện | Đề xuất |
|---|---|---|
| P1 | `PRICE_UNIT = 1000` khai báo 4 lần (`features`, `monitor`, `entry`, `sizing_inputs`) | Giữ 1 chỗ (`analysis/features.py` hoặc `market/rules.py`); các file khác import |
| P2 | Danh sách cảnh báo vị thế khai báo 3 lần: `monitor.ALARMS`, `sizing_inputs.ALARMS`, `transitions.HOLD_ALARM` | Dùng `monitor.ALARMS` |
| P3 | `transitions.NEW_SETUP_CAP` không được dùng; comment nhắc tới `alerts.new_setup_cap` nhưng config không có khoá này | Xoá |
| P4 | `plans/build.py` gọi `si.load_series(crawl, sym)` 2 lần cho mỗi ứng viên | Dùng lại `series` đã tải |
| P5 | `watchlist.STATES` không được dùng, và trùng với CHECK của schema | Dùng trong test để khớp CHECK của schema, hoặc xoá |
| P6 | CSS màu lặp ở `views.CSS` và `board.CSS` | Gộp vào lớp token (S12) |
| P7 | `ui/app.py` (547 dòng) và `cli.py` (602 dòng) dài | **Không tách** lúc này: rủi ro lớn hơn lợi ích. Chỉ tách nếu S12 làm `app.py` vượt 650 dòng, khi đó đưa các route board sang `ui/board_routes.py` |
| Giữ | `sizing/engine.BAND` dùng Fraction (engine tham chiếu chính xác); `rs20_scan.py` (đã đóng băng, có test parity); `qlib_pipeline.py` (nghiên cứu R04, có test); `buy scan` CSV (đường thủ công) | Không đổi |

## 6. Tiêu chí nghiệm thu và test

| Mã | Điều kiện, Thì |
|---|---|
| A-UI-a | Mọi trang không có URL ngoài (`http`, `//`) trong HTML/CSS; CSP không đổi |
| A-UI-b | Mọi cặp màu chữ / nền trong token đạt tương phản ≥ 4,5:1 (test tự tính từ mã hex) |
| A-UI-c | Board không có JS vẫn hiện đủ header, tab, movers, ngành; chỉ thiếu biểu đồ |
| A-UI-d | Board với 1.500 dòng render dưới 1 giây (ngân sách hiện có) |
| A-UI-e | Không có chuỗi "FireAnt" trong `src/` |
| A-UI-f | Movers chỉ gồm mã thanh khoản; Tăng + Đứng + Giảm = số mã có giá phiên asof |
| A-F5-a | LN âm thì P/E = `NOT_MEANINGFUL` |
| A-F5-b | Ngân hàng không hiện biên lợi nhuận gộp |
| A-F5-c | BCTC tính bằng VND, giá bằng nghìn đồng, thì EPS và P/E quy đổi đúng (test số tính tay) |
| A-F5-d | Khoá hết hạn thì `blocked (AUTH_KEY_EXPIRED)`, dữ liệu cũ giữ kèm ngày lấy |
| A-F5-e | Dòng thiếu thì hiện "—" kèm mã lý do, không bao giờ hiện 0 |
| A-F5-f | Lấy lại cùng số liệu thì không thêm dòng; số bị sửa thì thêm dòng mới với `first_seen_at` mới |
| A-F5-g | Khoá còn ≤ 5 ngày thì System và bản tin có nhắc |
| A-F6-a | Cảnh báo rebase với mã đang nắm còn hiện cho tới khi bấm Đã xem |

Test chạy offline với dữ liệu tổng hợp. Script tải dùng nguồn giả lập; không test nào gọi FHSC thật.

## 7. Quyết định cần chủ dự án

| # | Câu hỏi | Đề xuất |
|---|---|---|
| D-UI-1 | Theme tối cho **mọi** trang, hay chỉ Board? | Mọi trang, một lớp token |
| D-S11-1 | Phạm vi BCTC: nhóm cần xem (tối đa 50 mã mỗi lần, khoảng 1 giờ), hay thêm toàn bộ mã thanh khoản (khoảng 150–200 mã, 3–4 giờ mỗi tuần)? | Nhóm cần xem |
| D-S11-2 | Lên lịch `fundamentals` hằng tuần (thứ Bảy 09:00)? | Có, dạng task riêng |
| D-S11-3 | Đưa `fundamentals.sqlite` vào backup? | Có |
| D-SEC-1 | Xoá `temp_file/fhsc_key.txt` (có Secret Key) và thêm `temp_file/` vào `.gitignore`? | **Có, ngay** |

## 8. Thứ tự và công sức (ước lượng)

| Lát cắt | Nội dung | Phụ thuộc | Công sức |
|---|---|---|---|
| S11a | Nhắc khoá FHSC, cảnh báo rebase kèm xác nhận | — | 1 |
| S11b | Tải BCTC, `fundamentals.sqlite`, lệnh `fundamentals`, backup | D-S11-1..3 | 3–4 |
| S12 | Token tối, Board 3 cột, header, tab, movers, breadth, sparkline, legend, D/W | D-UI-1 | 4–5 |
| S11c | M01–M21, tab Tài chính, `analyze`, F01–F04 | S11b, S12 | 3–4 |
| S13 | Dọn code P1–P6 và review lại toàn bộ | sau cùng | 1 |

## 9. Ghi chú triển khai (S11a, S11b, S12, S11c, S13)

Những điểm làm khác hoặc cụ thể hơn bản kế hoạch, kèm lý do:

| # | Kế hoạch | Đã làm | Lý do |
|---|---|---|---|
| N1 | Lần lấy BCTC ghi vào `analysis_run` (SCANNER_V8, kind `fundamentals`) | Ghi vào bảng `fin_run` trong `fundamentals.sqlite`; không có SCANNER_V8 | `analysis_run` chỉ cho một dòng `running` (chỉ mục `ux_running`) và `run`/`refresh` từ chối khi có dòng đó. Lấy BCTC tới 1 giờ sẽ chặn `run` hằng ngày. Đổi CHECK của bảng bất biến cũng cần dựng lại bảng. System vẫn hiện tiến độ (đọc `fin_run`). |
| N2 | `vnstock.key_warn_days` | `fundamentals.key_warn_days` (mặc định 5), cùng `source`, `max_symbols`, `refetch_days` | Chỉ nguồn BCTC có khóa hết hạn; TCBS dùng phiên OTP. |
| N3 | Cột trái gồm nhóm và danh sách | Cột trái là nhóm; danh sách (10 cột sắp xếp được) nằm ở cột giữa, trên phần chi tiết mã | Danh sách 10 cột không đọc được trong 220 px. |
| N4 | Movers có tab [Tăng][Giảm][GT] | Ba mục `<details>` (mục đầu mở) | Không cần JS, không thêm tham số URL. |
| N5 | F01–F04 trong `analysis/commentary.py` | Trong `analysis/fundamentals.py`, kiểm tra cùng danh sách từ cấm `cm.FORBIDDEN` | Gần dữ liệu BCTC; vẫn tính khi xem, không lưu. |
| N6 | P/E, P/B cho ngân hàng bằng số cổ phiếu suy ra | Mẫu BCTC ngân hàng của FHSC không có dòng EPS quý: M14 dùng EPS năm gần nhất của nguồn (cờ `SOURCE_ANNUAL`), P/B là `MISSING_LINE`. Doanh thu ngân hàng = `IS_TOTAL_OPERATING_INCOME`. | Kiểm tra trên VCB ngày 25/12/2026. |
| N7 | P2: dùng `monitor.ALARMS` | Danh sách duy nhất ở `holdings/ledger.py` (thư viện chuẩn); `monitor` dùng lại | `analysis/snapshot.py` phải import được trong môi trường vnstock (không có pydantic); `monitor` cần `config`. |
| N8 | Lược đồ trong script | `scripts/fundamentals/schema.sql`, script và test của app dùng chung | Test của app không import được script (cần pandas). |
| N9 | Token màu | `--down` sáng lên `#F85A6A`; thêm `--link`, `--sel`, `--warn-bg`, `--bad-bg`, `--good-bg`. Test kiểm tra mọi màu chữ trên mọi nền ≥ 4,5:1. | Đỏ cũ chỉ đạt 4,5 trên `--hover` và dưới 4,5 trên dòng đang chọn. |
| N10 | Cảnh báo rebase | Ngày rebase lấy từ `crawl_job` (kind `rebase`, `done`); hiện khi ngày đó ≥ ngày lô mở cũ nhất và chưa có dòng `rebase_ack` (APP_STATE_V4, chỉ thêm) cho đúng (mã, ngày) | Rebase lần sau với cùng mã hiện lại cảnh báo. |

Dọn code (S13): P1 `PRICE_UNIT` chỉ còn ở `analysis/features.py`; P2 như N7 (gồm cả bản sao thứ tư `commentary.HOLDING_ALARMS`); P3 bỏ `NEW_SETUP_CAP`; P4 `build.py` tải chuỗi giá một lần; P5 bỏ `watchlist.STATES`; P6 màu CSS chỉ còn trong lớp token. Thêm: bỏ import thừa (`monitor.Path`, `test_ui` json/re/build_plans, `test_holdings` SCANNER_MIGRATIONS). P7: `ui/app.py` 597 dòng, chưa tách. Giữ nguyên các mục "Giữ".
