# SPEC — Bảng quyết định (kiểu FireAnt), biểu đồ TradingView, danh sách theo dõi, quét thị trường, báo cáo tài chính (S6–S11)

- **Trạng thái:** Bản nháp v2, ngày 2026-12-25, chờ chủ dự án duyệt. Chưa có dòng code nào cho spec này. Bản này thay thế v1 cùng ngày.
- **Dựa trên:** handoff §3.1, §8, §10, §12, §14; ADR-004, ADR-007, ADR-008, ADR-009, ADR-010; [SPEC holdings](SPEC-holdings-and-sell-alerts.md). S0 đến S5b đã giao.
- **Bản chất:** công cụ phân tích để chủ tài khoản tự xem xét. Không đặt lệnh, không khuyến nghị mua, bán hay giữ, không hứa hẹn lợi nhuận.
- **Người đọc:** chủ dự án, người duyệt quyết định ở §3. Người hoặc agent lập trình, làm theo §5 đến §10.

## 1. Nghiên cứu đầu vào

### 1.1 Nguồn báo cáo tài chính: fhsc, MCP hay nguồn khác?

| Phương án | Kết quả kiểm tra | Đánh giá |
|---|---|---|
| **FHSC Open API** (Chứng khoán Finhay; trong vnstock 6 là `Fundamental("fhsc")`) | Endpoint `GET /market/v2/financial-statement/statement`: báo cáo kết quả kinh doanh, bảng cân đối, lưu chuyển tiền tệ; theo năm hoặc quý; tối đa 5 kỳ mỗi trang, có phân trang. Ngoài ra có endpoint chỉ số tài chính tổng quan và phân tích theo kỳ. Khoá tạo tại invest.fhsc.com.vn/quan-ly-api sau khi đăng nhập tài khoản Finhay. **Khoá chỉ có hạn 30 ngày.** Chỉ cần header `X-FH-APIKEY`, không cần OTP. Có các gói "Free, Pro, Enterprise" nhưng **chưa thấy giá**. Không ghi ngày công bố báo cáo, không ghi rõ hợp nhất hay công ty mẹ. Điều khoản: chỉ để tham khảo, cấm phân phối lại hoặc tạo sản phẩm phát sinh. | **Đề xuất** (D1). Đây là nguồn có tài liệu duy nhất mà vnstock 6 hỗ trợ. |
| **vnstock-mcp** (cài bằng `vnstock install mcp`) | Là một máy chủ MCP bọc chính các nguồn của vnstock. Không phải nguồn dữ liệu mới, và chỉ dùng được khi hỏi trong chat. | **Loại** cho ứng dụng. Có thể dùng sau này để hỏi nhanh trong chat. |
| **FireAnt** | Không có API công khai cho nhà phát triển. Có "Datafeed API" cho doanh nghiệp (phải liên hệ) và MetaKit cho AmiBroker/MetaStock (gói trả phí, 425.000 đến 3.830.000 đ). Không có điều khoản cho phép truy cập tự động. | **Loại.** Tự lấy dữ liệu từ web FireAnt là rủi ro điều khoản. |
| **SSI FastConnect / DNSE Lightspeed** | Không có endpoint báo cáo tài chính, chỉ có giá, chỉ số và sự kiện doanh nghiệp. | Không dùng cho tài chính. Vẫn là ứng viên cho **sự kiện doanh nghiệp** (D2). |
| **Nguồn trả phí** (FiinPro, Vietstock DataFeed) | Có ngày công bố và lịch sử sửa đổi báo cáo (nghiên cứu R02). | Ngoài phạm vi, vì trái mục tiêu không tốn chi phí định kỳ (G3). |
| **Nhập tay CSV/Excel** từ báo cáo công bố | Miễn phí và hợp lệ cho dùng cá nhân, nhưng tốn công. | **Phương án dự phòng** nếu không dùng FHSC. |

### 1.2 Giao diện tham khảo: FireAnt

Trang `fireant.vn/b/dashboard` dựng hoàn toàn bằng JavaScript nên không đọc được bố cục. Phần trang chủ đọc được mô tả "FireAnt Terminal: bảng giá, biểu đồ, lọc cổ phiếu, dữ liệu doanh nghiệp và đặt lệnh trên một màn hình", có tổng quan thị trường, bản đồ nhiệt, bộ lọc 95 điều kiện, và biểu đồ riêng của FireAnt (không phải TradingView). Vì vậy **thiết kế dưới đây lấy từ mô tả của chủ dự án**: nhóm ở bên trái, danh sách và nhận xét ở bên phải, bấm vào một mã thì hiện biểu đồ, chỉ báo và nhận xét chi tiết. FireAnt chỉ là cảm hứng; spec này không sao chép bố cục hay nhãn hiệu của họ.

### 1.3 Biểu đồ TradingView

| Phương án | Kiểm tra | Đánh giá |
|---|---|---|
| **TradingView Lightweight Charts 5.x** (bản mới nhất 5.4) | Giấy phép Apache-2.0. Một file JS độc lập (`lightweight-charts.standalone.production.js`), dùng offline được. Có nến, cột khối lượng, đường chồng lên giá (MA), và **nhiều ô biểu đồ từ bản 5.0** (để vẽ RSI, MACD). Giấy phép bắt buộc ghi công: hiển thị NOTICE kèm liên kết tradingview.com, có thể dùng tuỳ chọn `attributionLogo`. | **Chọn.** Vẽ bằng **dữ liệu TCBS của chính ta**, nên đúng với số liệu dùng để ra quyết định, và dữ liệu không rời khỏi máy. |
| TradingView Widgets | Dùng dữ liệu của TradingView ("We don't have an API that gives access to data"), nạp script từ tradingview.com, mang thương hiệu TradingView. | **Loại.** Dữ liệu khác với dữ liệu ta dùng để quyết định, không vẽ được kế hoạch hay điểm cắt lỗ của ta, vi phạm nguyên tắc giao diện không tải gì từ internet, và để lộ việc anh/chị đang xem mã nào. |
| TradingView Advanced Charts | Bản miễn phí nhưng phải xin cấp. Điều khoản chưa kiểm chứng được. Nặng hơn nhiều. | Hoãn lại. Chỉ cân nhắc nếu Lightweight không đủ. |

### 1.4 Repo `DR-lin-eng/stock-scanner`

Đã đánh giá ở v1. Giữ ý tưởng "trang một mã", loại điểm tổng 0–100, loại LLM đưa chiến lược, loại phần dữ liệu thị trường Trung Quốc. Kết luận này không đổi.

## 2. Thảo luận của tổ chuyên gia

**BA (câu chuyện người dùng).** "Mỗi tối sau khi có giá, tôi mở **một màn hình** và thấy ngay nhóm nào có việc: vị thế chạm cắt lỗ, mã đạt điều kiện mua phiên tới, mã theo dõi đang yếu đi. Tôi bấm từng mã, xem biểu đồ và nhận xét, rồi quyết định trong khoảng 10 phút. Mọi con số khớp với dữ liệu mà hệ thống dùng để cảnh báo." Từ đó rút ra yêu cầu: các nhóm phải theo **logic của dự án** (trạng thái vị thế, kế hoạch S4, RS20, trạng thái theo dõi, ngành), không theo kiểu "top tăng giá" chung chung.

**Chuyên gia giao dịch (nội dung biểu đồ).**
- **Ô giá:** nến ngày, SMA20/50/200, khối lượng.
- **Đường ngang của kế hoạch:** vùng giá vào, điểm cắt lỗ, mục tiêu.
- **Vị thế:** đường giá vốn, dấu mua và bán tại ngày khớp.
- **Ô phụ:** RSI14 và MACD(12,26,9), bật tắt được.
- **Khung thời gian:** 3T, 6T, 1N, 3N, Tất cả. Chỉ có dữ liệu ngày, không có dữ liệu trong phiên.
- **Cột danh sách:** Mã, Sàn, Giá, %, phân vị RS20, khoảng cách tới SMA20, ATR%, giá trị giao dịch 20 phiên, trạng thái, nhận xét ngắn.
- **Màu theo quy ước bảng giá Việt Nam:** tím = trần, xanh lam = sàn, vàng = tham chiếu, xanh lá = tăng, đỏ = giảm. Chủ dự án xác nhận ở D6.

**Chuyên gia tài chính.**
- **Nguồn:** dùng FHSC, nhưng chỉ hiển thị **tóm tắt có ghi kỳ báo cáo**. Không gán ngày công bố, vì nguồn không cung cấp.
- **Phạm vi:** khoảng 5 kỳ năm và 8 kỳ quý gần nhất.
- **Chỉ số:** bộ M01–M21 của nghiên cứu R07.
- **Ngân hàng, bảo hiểm:** dùng chỉ số riêng hoặc ghi "không tính được".
- **Đơn vị:** quy đổi VND ↔ nghìn đồng ngay ở bước đọc dữ liệu.
- **Lưu ý vận hành:** khoá FHSC hết hạn sau 30 ngày, nên phải đổi khoá hằng tháng.
- **Chấm điểm:** không chấm điểm tài chính và không đưa tài chính vào xếp hạng (ADR-008).

**Chuyên gia quản trị rủi ro.**
1. Nhóm "Vị thế cần xem xét" luôn ở **trên cùng**, có số đếm, không ẩn được.
2. Băng đỏ "giá cũ" hoặc "phiên TCBS hết hạn" phủ lên toàn bộ màn hình. Không được hiển thị nhận xét như thể dữ liệu là mới.
3. Nhận xét là **câu dựng từ mẫu cố định**, mỗi câu dẫn từ một con số có thật. Không có từ khuyến nghị, không dùng LLM.
4. Ở trang chi tiết, khối rủi ro (cắt lỗ, ATR, thanh khoản, khả năng mở cửa vượt vùng giá) đứng **trước** khối cơ hội.
5. Không dùng TradingView Widgets: biểu đồ phải hiển thị đúng dữ liệu mà hệ thống dùng để cảnh báo.
6. Chỉ chạy tại `127.0.0.1`, theo điều khoản TCBS (§3c) và FHSC (§2, §5).

**Product owner (cắt lát).**
- **Giá trị cao nhất:** Bảng quyết định v1 gồm thanh thị trường, các nhóm vị thế, kế hoạch và theo dõi, danh sách kèm nhận xét, và chi tiết có biểu đồ. Bản này chỉ cần dữ liệu giá đang có.
- **Tiếp theo:** đưa quét thị trường và nhóm theo ngành vào lần chạy hằng ngày.
- **Sau đó:** báo cáo tài chính (khi có D1), rồi ghi lại kết quả từng kế hoạch.
- **Hoãn:** dùng LLM.
- **Ràng buộc kỹ thuật:** không thêm framework frontend, không bước build, không npm. Dùng một file JS viết tay cộng file Lightweight Charts đặt sẵn trong repo.

**Bất đồng đã giải quyết:**

| # | Vấn đề | Kết luận |
|---|---|---|
| R1 | Điểm tổng 0–100 | Không làm. Dùng bảng 7 tiêu chí đạt hoặc không đạt, kèm số liệu. Dòng "x/7" chỉ để đọc, **không dùng để sắp xếp** |
| R2 | RSI và MACD | Hiển thị ở ô phụ với tham số cố định, nhãn "chỉ mô tả". Không đưa vào tiêu chí hay xếp hạng |
| R3 | Bối cảnh thị trường có chặn mua không | Không chặn, chỉ để quan sát (handoff §8.3) |
| R4 | Nhận xét viết bằng LLM | Không. Dùng mẫu câu xác định (§6.4). Phương án LLM (F8) hoãn lại |
| R5 | TradingView Widgets hay Lightweight Charts | Lightweight Charts, đặt sẵn trong repo, dữ liệu của ta |
| R6 | Cho phép sắp xếp danh sách | Được sắp xếp theo các cột dữ liệu. Cột "x/7" và cột nhận xét không sắp xếp được. Mỗi nhóm có thứ tự mặc định riêng (§5.2) |

## 3. Quyết định cần chủ dự án

| # | Câu hỏi | Mặc định nếu chưa trả lời |
|---|---|---|
| D1 | Mở tài khoản **Finhay** và tạo khoá FHSC để lấy báo cáo tài chính (đổi khoá mỗi 30 ngày)? | Không. Tab tài chính hiện "chưa có nguồn" |
| D2 | Lấy khoá **dnse hoặc ssi** để có sự kiện doanh nghiệp (cổ tức, chia tách)? | Không. Dùng `--rebase` kèm cảnh báo |
| D3 | Danh sách mã theo dõi ban đầu | Rỗng. Thêm hoặc xoá ngay trên bảng |
| D4 | Duyệt các ngưỡng **EXPERIMENTAL** (§6.2) | Dùng giá trị đề xuất, gắn nhãn |
| D5 | Giờ mở phiên TCBS bằng OTP mỗi ngày | Nhắc khi phiên còn dưới 2 giờ hoặc đã hết |
| D6 | Giao diện tiếng Việt và quy ước màu bảng giá Việt Nam | **Bảng quyết định dùng tiếng Việt.** Các màn hình S5b giữ tiếng Anh cho tới khi có quyết định |
| D7 | LLM tóm tắt (F8)? | Không làm trong Phase 1 |

## 4. Phạm vi

**Trong phạm vi:** F1 đến F7 và F9. F8 chỉ ghi ràng buộc thiết kế.
**Ngoài phạm vi:**
- đặt lệnh;
- bảng giá thời gian thực, dữ liệu trong phiên;
- bản đồ nhiệt;
- bộ lọc 95 điều kiện;
- tin tức;
- điểm tổng hợp;
- mô hình ML chạy thật (vẫn theo ADR-007);
- xác suất tăng giá.

## 5. Yêu cầu chức năng

Mỗi tiêu chí nghiệm thu viết dạng "Cho / Khi / Thì" và có kiểm thử viết **trước** khi code, chạy trên dữ liệu giả lập.

### F1 — Bảng quyết định `/board` (màn hình mặc định của `ai-scanner ui`)

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│ VNINDEX 1.725,4 ▲0,8% · VN30 · HNX · UPCOM │ Thị trường: MIXED │ Giá: 24/12 ✔ │ TCBS: còn 5h │
├────────────────────────┬─────────────────────────────────────────────────────────────────┤
│ NHÓM                   │ DANH SÁCH: Thiết lập mua phiên tới (3)               [Lọc sàn ▾] │
│ ⚠ Vị thế cần xem (1)   │ Mã  Sàn  Giá    %    RS20  vs SMA20 ATR%  GTGD20  x/7  Nhận xét    │
│ ● Vị thế đang nắm (4)  │ FPT HOSE 49,66 +1,2  95   +2,1%   3,4   120 tỷ  6/7  RS mạnh, …   │
│ ★ Thiết lập mua (3)    │ …                                                                  │
│ ◆ Theo dõi             ├─────────────────────────────────────────────────────────────────┤
│    Đạt thiết lập (2)   │ CHI TIẾT FPT   [3T 6T 1N 3N Tất cả] [RSI] [MACD] [+Theo dõi]     │
│    Chờ (5)             │ ┌─────────────────────────────────────────────────────────────┐ │
│    Yếu đi (1)          │ │ nến + SMA20/50/200 + vùng giá vào/cắt lỗ/mục tiêu + mua/bán   │ │
│    Thiếu dữ liệu (0)   │ │ khối lượng                                                    │ │
│ ▲ Quét thị trường      │ │ (ô RSI14) (ô MACD)                                            │ │
│    Ứng viên (5)        │ └─────────────────────────────────────────────────────────────┘ │
│    Gần đạt (12)        │ Rủi ro · Xu hướng · Sức mạnh · Thanh khoản · Kế hoạch/Vị thế ·    │
│ ▣ Theo ngành (18)      │ Tài chính · Dữ liệu · Bảng 7 tiêu chí · Miễn trừ                  │
│ ! Dữ liệu cần chú ý (9)│                                                                   │
└────────────────────────┴─────────────────────────────────────────────────────────────────┘
```

**F1.1 Thanh trên cùng.**
- VNINDEX, VN30, HNXINDEX, UPCOMINDEX: giá đóng cửa và % thay đổi.
- Trạng thái thị trường F4.
- Ngày dữ liệu và độ mới.
- Hạn phiên TCBS (F7.2).
- Khi giá cũ: băng đỏ phủ toàn trang.

**F1.2 Cột nhóm bên trái**, có số đếm và thứ tự cố định:
1. **Vị thế cần xem:** các trạng thái cảnh báo của S2/S3. Luôn ở trên cùng, không ẩn được.
2. **Vị thế đang nắm.**
3. **Thiết lập mua phiên tới:** kế hoạch S4 đang mở.
4. **Theo dõi:** tách thành Đạt thiết lập / Chờ / Yếu đi / Thiếu dữ liệu (F2).
5. **Quét thị trường:** Ứng viên (đạt tiêu chí cơ sở) và Gần đạt (thiếu đúng một trong C1 hoặc C2) (F3).
6. **Theo ngành:** ICB cấp 2, mỗi ngành mở ra danh sách mã của ngành đó (F4).
7. **Dữ liệu cần chú ý:** mã vừa được tải lại lịch sử, mã có giá cũ, mã không có dữ liệu.

**F1.3 Danh sách bên phải.**
- Cột: Mã, Sàn, Giá, % ngày, phân vị RS20, khoảng cách tới SMA20, ATR14%, GTGD trung vị 20 phiên, trạng thái, x/7, nhận xét ngắn (một câu, §6.4).
- Màu theo quy ước Việt Nam (D6).
- Sắp xếp theo cột dữ liệu; cột x/7 và cột nhận xét không sắp xếp được.
- Có bộ lọc theo sàn.

**F1.4 Khu chi tiết khi bấm một mã.**
- **(a) Biểu đồ Lightweight Charts:**
  - nến ngày, SMA20/50/200, khối lượng;
  - đường ngang cho vùng giá vào, cắt lỗ, mục tiêu (nếu có kế hoạch) và giá vốn (nếu đang nắm);
  - dấu mua và bán tại ngày khớp;
  - đường trần và sàn của phiên tới;
  - ô RSI14 và ô MACD, bật tắt được;
  - các nút khung thời gian;
  - ghi công TradingView.
- **(b) Nhận xét chi tiết theo khối:** Rủi ro → Xu hướng → Sức mạnh tương đối → Biến động và thanh khoản → Kế hoạch/Vị thế → Tài chính (F5) → Dữ liệu.
- **(c) Bảng 7 tiêu chí.**
- **(d) Nút thao tác:** Thêm hoặc bỏ theo dõi, Mở kế hoạch, Ghi giao dịch. Các nút này dẫn tới form có sẵn của S5b.
- **(e) Chân trang miễn trừ.**

**F1.5 Lệnh dòng tương đương:** `ai-scanner analyze <MÃ>` in ra phần nhận xét và bảng tiêu chí.

**F1.6 Đường dẫn:** `/board?g=<nhóm>&t=<mã>`. Mở lại đường dẫn sẽ về đúng nhóm và mã. Không dùng cookie.

Tiêu chí nghiệm thu:
- **A-F1-a:** Cho giá cũ (trễ từ 1 phiên trở lên), Thì băng đỏ hiện, mọi nhận xét có hậu tố "(dữ liệu ngày …)", tiêu chí C6 = KHÔNG.
- **A-F1-b:** Cho 1.500 mã trong ảnh chụp, Thì `/board` trả về trong dưới 1 giây, và JSON biểu đồ của một mã có 1.741 phiên trả về trong dưới 300 ms, trên máy này.
- **A-F1-c:** Nhóm "Vị thế cần xem" có 1 mã, Thì nhóm hiện đầu tiên và được chọn sẵn khi mở trang.
- **A-F1-d:** Trang không tải tài nguyên ngoài `127.0.0.1`. Kiểm bằng CSP và bằng kiểm thử quét HTML tìm `http`.
- **A-F1-e:** Kiểm thử từ khoá: không có "nên mua", "nên bán", "khuyến nghị", "chắc chắn" ngoài chân trang miễn trừ.
- **A-F1-f:** Các mức giá trên biểu đồ (giá vào, cắt lỗ, giá vốn) bằng đúng giá trị lưu trong cơ sở dữ liệu, kiểm qua JSON.
- **A-F1-g:** Mã chưa đủ 200 phiên thì không vẽ SMA200 và ghi rõ lý do.

### F2 — Danh sách theo dõi trong lần chạy hằng ngày (A19)

F2.1 Mỗi lần `run` đánh giá mọi mã trong `watchlist` và xếp vào một trong bốn trạng thái:
- `ENTRY_SETUP`: đạt C1 và C2;
- `WAIT`;
- `WEAKENING`: phiên trước là ENTRY_SETUP, hoặc giá đóng cửa vừa cắt xuống dưới SMA20;
- `INSUFFICIENT_DATA`.

Các ngưỡng là EXPERIMENTAL (D4).

F2.2 Mỗi lần trạng thái đổi, ghi một sự kiện `alert_event(context='watchlist')`. Trạng thái không đổi thì không gửi lại.

F2.3 Bản tin có thêm mục "Danh sách theo dõi".

F2.4 Mã đang theo dõi nhưng không nắm giữ thì không bao giờ nhận số lượng bán.

Tiêu chí nghiệm thu:
- **A-F2-a:** Chạy hai lần trong cùng một phiên thì không sinh sự kiện trùng.
- **A-F2-b:** Mã chưa sở hữu chuyển sang WEAKENING, Thì nội dung ghi "điều kiện thiết lập yếu đi", không có số lượng bán.
- **A-F2-c:** Mã vừa theo dõi vừa đang nắm giữ, Thì xử lý theo vị thế, còn nhóm Theo dõi ghi "đang nắm giữ".

### F3 — Quét thị trường trong `run` (A05, A25, A28)

F3.1 `run` tính ảnh chụp đặc trưng (§6.3) cho toàn bộ mã đủ điều kiện, sau đó lập kế hoạch qua `buy scan` có sẵn (S4). Ngoại lệ:
- Độ phủ dưới 80%: trạng thái `PARTIAL_RANKING`, không lập kế hoạch.
- Không có mã nào đạt: `NO_CANDIDATES`. Đây là kết quả hợp lệ.

F3.2 Nhóm "Gần đạt": thiếu đúng một trong hai tiêu chí C1, C2, chỉ để quan sát và không lập kế hoạch.

F3.3 UPCoM ghi "ngoài phạm vi mô phỏng khớp lệnh" (ADR-009).

Tiêu chí nghiệm thu:
- **A-F3-a:** Chỉ có giá chỉ số là mới (giá cổ phiếu cũ), Thì không lập kế hoạch và bản tin ghi rõ lý do.
- **A-F3-b:** Quét hai lần trong cùng phiên thì không có kế hoạch trùng.
- **A-F3-c:** Độ phủ 79%, Thì trạng thái `PARTIAL_RANKING` kèm số đếm chính xác.

### F4 — Bối cảnh thị trường và ngành (chỉ để quan sát)

F4.1 **Trạng thái thị trường** dựa trên VNINDEX so với SMA50 và độ rộng thị trường (% mã đủ điều kiện có giá đóng cửa trên SMA20):
- `STRONGER`: cả hai đều tích cực;
- `WEAKER`: cả hai đều tiêu cực;
- `MIXED`: còn lại.

F4.2 **Ngành:** RS20 trung vị theo ICB cấp 2, cần ít nhất 5 mã mỗi ngành. Mã thiếu mã ngành xếp vào "Chưa phân ngành", không đoán.

F4.3 **Không chặn** kế hoạch mua.

Tiêu chí nghiệm thu:
- **A-F4-a:** Ngành có dưới 5 mã thì hiện "không đủ mã".
- **A-F4-b:** Số đếm của các nhóm ngành cộng lại bằng số mã đủ điều kiện.

### F5 — Tài chính qua FHSC (cần D1; ADR-008)

F5.1 Script `scripts/fundamentals/fetch.py` chạy trong môi trường vnstock với nguồn `fhsc`.
- Lấy 3 loại báo cáo, theo năm và theo quý.
- Ghi vào bảng chỉ ghi thêm, kèm `period`, `retrieved_at` và `known_from_basis='first_observed'`.
- Phạm vi: các mã đang nắm giữ, đang theo dõi và mã ứng viên, khoảng 50 mã mỗi tuần, không quét toàn thị trường.

F5.2 Tab "Tài chính" hiển thị:
- bộ chỉ số M01–M21 cùng mã lý do khi không tính được;
- ngân hàng và bảo hiểm: `NOT_COMPUTABLE_*`;
- mẫu số không dương: `NOT_MEANINGFUL`;
- **không bao giờ hiển thị 0 thay cho dữ liệu thiếu**;
- nhãn "Kỳ Q3/2026, lấy ngày …".

F5.3 Dữ liệu tài chính không đưa vào xếp hạng hay vào bảng tiêu chí.

F5.4 Khoá FHSC sắp hết hạn (30 ngày): trang System và bản tin nhắc trước 5 ngày. Khoá do người dùng tự đặt bằng `vnstock keys set fhsc`.

Tiêu chí nghiệm thu:
- **A-F5-a:** Lợi nhuận âm, Thì P/E = `NOT_MEANINGFUL`.
- **A-F5-b:** Ngân hàng không hiển thị biên lợi nhuận gộp.
- **A-F5-c:** Báo cáo tính bằng VND, giá tính bằng nghìn đồng, Thì EPS và P/E được quy đổi đúng.
- **A-F5-d:** Khoá hết hạn, Thì trạng thái `blocked (AUTH_KEY_EXPIRED)` và dữ liệu cũ vẫn giữ kèm ngày lấy.

### F6 — Điều chỉnh do sự kiện doanh nghiệp (A15)

F6.1 Mã bị `--rebase` xuất hiện trong nhóm "Dữ liệu cần chú ý". Nếu đang nắm giữ mã đó, hiện cảnh báo "lịch sử giá được điều chỉnh ngày …, giá vốn của bạn không tự điều chỉnh".

F6.2 Khi có D2: đọc sự kiện doanh nghiệp, đề xuất bút toán điều chỉnh để chủ dự án xác nhận. Không tự ghi.

Tiêu chí nghiệm thu:
- **A-F6-a:** Cảnh báo tồn tại cho tới khi chủ dự án xác nhận.

### F7 — Tác vụ dài và phiên TCBS

F7.1 Trang System có mục "Đang chạy":
- đọc `analysis_run` và `crawl_job`, chỉ đọc;
- hiển thị số đã xong / tổng số, lỗi, số mã phải tải lại lịch sử, thời gian còn lại ước tính;
- tự tải lại mỗi 30 giây khi có tác vụ đang chạy.

F7.2 Thanh trên cùng hiển thị hạn phiên TCBS.
- Đọc từ `vnstock keys --json` trong môi trường vnstock, chỉ lấy tên nguồn và giờ hết hạn, không bao giờ lấy khoá.
- Đọc lỗi thì hiện "không đọc được trạng thái phiên", trang vẫn hoạt động bình thường.

### F8 — LLM tóm tắt: hoãn (D7)

Ràng buộc nếu sau này làm:
- tắt mặc định;
- đầu vào chỉ là JSON nhận xét của F1;
- mỗi con số trong đầu ra phải có trong đầu vào, nếu không thì bỏ đoạn đó;
- cấm từ khuyến nghị;
- không gửi danh mục hay giao dịch ra ngoài.

### F9 — Ghi kết quả kế hoạch (handoff §3.1 luồng 4)

F9.1 Mỗi kế hoạch, kể cả kế hoạch bị bỏ qua, được ghi kết quả tại phiên t+11. Các trường:
- giá mở cửa t+1, giá mở cửa t+11;
- lợi nhuận sau phí ước tính;
- có chạm điểm cắt lỗ hay không (theo giá đóng cửa);
- trạng thái ngoại lệ: `NOT_MATURED`, `ENTRY_UNOBSERVED`, `CA_UNRESOLVED`.

F9.2 Báo cáo hằng tuần, kèm nhãn "mẫu nhỏ, không đủ kết luận". Bảng quyết định có thêm một nhóm "Kết quả kế hoạch" ở cuối.

Tiêu chí nghiệm thu:
- **A-F9-a:** Kế hoạch chưa tới t+11, Thì trạng thái `NOT_MATURED`.
- **A-F9-b:** Mã bị `--rebase` trong khoảng t đến t+11, Thì trạng thái `CA_UNRESOLVED`.

## 6. Hợp đồng dữ liệu

### 6.1 Đặc trưng

Tất cả dùng giá đã điều chỉnh và chỉ dữ liệu đến hết phiên t. Viết thành **module thuần Python** `analysis/features.py`, không dùng pandas, để chạy được trong môi trường ứng dụng.

| Tên | Công thức | Số phiên tối thiểu |
|---|---|---|
| `ret_n` (n = 5, 20, 60) | close_t / close_{t−n} − 1 | n+1 |
| `sma_n` (n = 20, 50, 200), `dist_sma_n` | trung bình; close / sma − 1 | n |
| `rs20`, `rs20_pct` | ret_20(mã) − ret_20(VNINDEX); xếp hạng trung vị (midrank) trong nhóm đủ điều kiện | 21 phiên, ít nhất 30 mã |
| `atr14`, `atr14_pct` | trung bình đơn của 14 TR (dùng **đúng một hàm** với `holdings/monitor.py` và NATR14 của bản quét cơ sở; quyết định S6: không đổi sang Wilder để không làm lệch cảnh báo dừng lỗ động đang chạy) | 15 |
| `vol_ratio` | vol_t / trung vị(vol t−20..t−1) | 21 |
| `turnover20_vnd` | trung vị(close × 1.000 × volume, 20 phiên) | 20 |
| `rsi14`, `macd(12,26,9)` | phương pháp Wilder; EMA | 15; 35 |
| `ceiling`, `floor` phiên tới | theo luật biên độ và bước giá của S4 (`market/rules.py`) | 1 |

Thiếu dữ liệu: trả về `None` kèm mã lý do. Không nội suy.

### 6.2 Ngưỡng EXPERIMENTAL (D4)

| Ngưỡng | Giá trị đề xuất |
|---|---|
| Phân vị RS20 | ≥ 90 (theo R06) |
| Giá đóng cửa so với SMA20 | close > SMA20 (theo R06) |
| Độ rộng thị trường | 50% |
| Độ phủ quét tối thiểu | 80% |
| Số mã tối thiểu mỗi ngành | 5 |
| Nhắc phiên TCBS | còn 2 giờ |
| Nhắc khoá FHSC | còn 5 ngày |

Tất cả đặt trong `config.py` và luôn hiển thị kèm nhãn EXPERIMENTAL.

Ghi chú S6:
- Phân vị RS20 ≥ 90, close > SMA20 và ngưỡng thanh khoản 10 tỷ là giá trị đã đăng ký của R06. Vì vậy chúng là hằng số trong `analysis/features.py`, không phải cài đặt.
- Khoảng ATR của C4 lấy từ `sizing.stop_min_pct..stop_max_pct`.
- Mã "đang hoạt động" là mã có phiên trong 21 phiên tính tới phiên cổ phiếu mới nhất. Mốc không tính theo chỉ số, nên khi chỉ có giá chỉ số mới, các mã vẫn hiện, bị đánh dấu chậm và không được xếp hạng.

Ghi chú S10:
- F7.2: `vnstock keys` không có cờ `--json`. Hạn phiên đọc bằng `vnstock._oapi.status()` trong môi trường vnstock (hàm này không đọc khoá). Bộ dò chỉ in 3 trường `auth`, `session`, `expires_in_s` của nguồn đang dùng. Màn hình đọc tối đa 5 phút một lần (mỗi lần khoảng 0,8 giây). Ngưỡng nhắc là `vnstock.session_warn_hours`.
- F9: `CA_UNRESOLVED` khi mã bị `--rebase` bất kỳ lúc nào từ t trở đi, không chỉ trong t..t+11. Rebase sau t+11 cũng đổi cơ sở giá của các phiên đó. Kết quả đã ghi là bất biến (`plan_result`).
- F9: kế hoạch bị bỏ qua vì mở cửa vượt giá vào được ghi `NOT_FILLED`, kèm lợi nhuận "nếu đã mua". Báo cáo tuần xem bằng `ai-scanner buy results` và nhóm "Kết quả kế hoạch"; bản tin chỉ ghi kết quả của lần chạy.
- F7.1: `refresh` ghi số mã dự kiến (`coverage_json.planned`) khi bắt đầu, để tính tiến độ và thời gian còn lại.

Ghi chú S9:
- Độ phủ = số mã thanh khoản (doanh số trung vị 20 phiên ≥ 10 tỷ) có giá phiên asof ÷ số mã thanh khoản đang hoạt động. Không tính trên mọi mã, vì nhiều mã UPCoM không giao dịch hằng ngày (đo trên dữ liệu thật: 68% mọi mã, 100% mã thanh khoản).
- "Gần đạt" thu hẹp so với F3.2: thiếu đúng một trong C1, C2 **và sát ngưỡng**. Tức là đạt C2 nhưng giá dưới SMA20, hoặc đạt C1 và phân vị trong `near_pct_band` (10) điểm dưới 90. Nếu "thiếu một bất kỳ", nhóm này sẽ chiếm nửa thị trường khi thị trường tăng.
- Trạng thái quét: `STALE`, `PARTIAL_RANKING`, `INSUFFICIENT_CROSS_SECTION`, `NO_CANDIDATES` hoặc `OK`. Chỉ khi `OK` mới lập kế hoạch, qua `plans/build.py` (S4). Kế hoạch được lưu trước transaction của run, giống `buy scan`.

### 6.3 Ảnh chụp hằng ngày

Bảng mới trong `scanner.sqlite`, chỉ ghi thêm (ADR-004), do `run` ghi:
- `stock_snapshot(session_date, vintage_seq, symbol, metrics_json, criteria_json, groups_json, comment_codes_json, run_id)`;
- `market_context(session_date, vintage_seq, …)`;
- `watchlist_state`;
- `plan_outcome`.

Bảng quyết định chỉ đọc ảnh chụp mới nhất. Giao diện **không tính lại** khi người dùng nhấn chuột, nên con số trên màn hình luôn khớp với bản tin.

Bảng `fin_statement` (F5) nằm trong `market_daily.sqlite` và chỉ do script tải dữ liệu ghi.

### 6.4 Mẫu nhận xét (xác định, có mã)

Mỗi câu nhận xét là một mẫu có mã, và mọi con số trong câu lấy từ ảnh chụp. Ví dụ:

| Mã | Điều kiện | Câu |
|---|---|---|
| T01 | close > SMA20 > SMA50 | "Giá {close} trên SMA20 ({d20:+.1%}) và SMA20 trên SMA50: xu hướng ngắn hạn đi lên." |
| T02 | close < SMA20 | "Giá {close} dưới SMA20 ({d20:+.1%})." |
| S01 | rs20_pct ≥ 90 | "RS20 phân vị {p}: mạnh hơn {p}% mã đủ điều kiện trong 20 phiên." |
| V01 | atr14_pct > 12% | "Biến động lớn: ATR14 {a:.1%}/phiên, vượt khoảng cắt lỗ mặc định 3–12%." |
| L01 | turnover20 < ngưỡng R06 | "Thanh khoản thấp: GTGD trung vị 20 phiên {x} tỷ, dưới ngưỡng." |
| R01 | đang nắm và close ≤ stop × 1,03 | "Giá cách điểm cắt lỗ {s} chỉ {k:.1%}." |
| D01 | mã vừa bị tải lại lịch sử | "Lịch sử giá được điều chỉnh ngày {d}; kiểm tra cổ tức/cổ phiếu thưởng." |

Danh mục đầy đủ, khoảng 30 mẫu, viết ở lát S6. Kiểm thử phải chứng minh mỗi mẫu chỉ được dùng khi điều kiện của nó đúng. Nhận xét ngắn trong danh sách là câu có mức ưu tiên cao nhất, theo thứ tự Rủi ro trước, Cơ hội sau.

### 6.5 API nội bộ (chỉ GET, chỉ đọc, cùng nguồn gốc)

- `/api/board?g=<nhóm>`: danh sách mã của nhóm.
- `/api/stock?t=<mã>`: nhận xét, bảng tiêu chí, kế hoạch và vị thế.
- `/api/bars?t=<mã>&n=<số phiên>`: OHLCV kèm các chuỗi SMA, RSI, MACD đã tính.
- `/static/lightweight-charts.standalone.production.js` (đặt sẵn trong repo, có kèm NOTICE) và `/static/board.js`.
- **CSP đổi** thành `default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'self'; …`. Không có script nội tuyến.

## 7. Yêu cầu phi chức năng

1. Không thêm gói Python vào môi trường ứng dụng. Không npm, không bước build. File JS bên ngoài duy nhất là Lightweight Charts, khoá phiên bản và ghi mã băm SHA-256 trong `docs/THIRD_PARTY.md`.
2. Chỉ chạy tại `127.0.0.1`, giữ nguyên kiểm tra Host, token CSRF và các header bảo mật như S5b. Không tải tài nguyên từ internet.
3. Đáp ứng thời gian theo A-F1-b.
4. Ngôn ngữ trung tính. Tiếng Việt cho bảng quyết định (D6).
5. Mọi khối thông tin ghi rõ ngày dữ liệu, nguồn và độ phủ.
6. Khoá API (TCBS, FHSC) không bao giờ đi qua ứng dụng.
7. Trình duyệt hỗ trợ: Edge hoặc Chrome trên máy này. Màn hình từ 1.366 px trở lên.

## 8. Lát giao hàng

Mỗi lát viết kiểm thử trước, code sau, rồi cập nhật USER_MANUAL.

| Lát | Nội dung | Phụ thuộc | Bằng chứng hoàn thành | Ước lượng (ngày công, bán thời gian) |
|---|---|---|---|---|
| **S6** | `analysis/features.py`, ảnh chụp hằng ngày trong `run`, F4, mẫu nhận xét, lệnh `ai-scanner analyze` | Có giá cổ phiếu mới (đang tải) | Đặc trưng khớp số tính tay; ảnh chụp 1.500 mã ghi trong dưới 60 giây | 4–5 |
| **S7** | Bảng quyết định `/board`: các nhóm, danh sách, chi tiết, Lightweight Charts, API nội bộ, CSP | S6 | A-F1-a đến g; người dùng thử 1 buổi tối | 5–6 |
| **S8** | F2 theo dõi trong `run`, các nhóm Theo dõi, bản tin | S6 | A-F2-a đến c | 2–3 |
| **S9** | F3 quét trong `run`, nhóm Ứng viên và Gần đạt, nhóm Ngành | S6, S8 | A-F3-a đến c, A-F4-a, b | 2–3 |
| **S10** | F9 kết quả kế hoạch, F7 tác vụ dài và phiên TCBS | S9 | A-F9-a, b | 2–3 |
| **S11** | F6.1 cảnh báo sau `--rebase`; F5 FHSC (nếu D1); F6.2 (nếu D2) | D1, D2 | A-F6-a; A-F5-a đến d | 1 + 4–6 + 3–4 |

Sau S10: vận hành thử trên giấy **ít nhất 8 tuần**. Không bàn về hiệu quả trước mốc này.

## 9. Tệp dự kiến

**Mới:**
- `src/ai_stock_scanner/analysis/{features,snapshot,market,commentary,watchlist}.py`
- `src/ai_stock_scanner/outcomes/track.py`
- `src/ai_stock_scanner/ui/static/{board.js,board.css,lightweight-charts.standalone.production.js,NOTICE-lightweight-charts}`
- `scripts/fundamentals/fetch.py`
- `docs/THIRD_PARTY.md`
- `tests/test_{features,snapshot,commentary,board,watchlist,outcomes}.py`

**Sửa:**
- `ui/app.py`: route mới, phục vụ file tĩnh, CSP
- `ui/views.py`
- `alerts/run.py`, `alerts/digest.py`
- `storage/schema.py`: migration
- `config.py`
- `cli.py`: lệnh `analyze`, `watch`
- `docs/USER_MANUAL.md`

## 10. Rủi ro

| Rủi ro | Giảm thiểu |
|---|---|
| Phiên TCBS hết hạn nên lần chạy 15:40 không có giá | Nhắc trên thanh trên cùng (F7.2); băng đỏ; không bao giờ nhận dữ liệu là mới |
| Khoá FHSC hết hạn sau 30 ngày; chưa rõ giá gói Free/Pro | Nhắc trước 5 ngày; dữ liệu cũ vẫn giữ kèm ngày lấy; xác minh giá trước khi chọn D1 |
| Người dùng hiểu "x/7" hay nhận xét là lời khuyên | Không sắp xếp theo x/7; mẫu câu trung tính; kiểm thử từ khoá; chân trang miễn trừ |
| Biểu đồ khác với dữ liệu dùng để cảnh báo | Chỉ một nguồn (ảnh chụp và bảng giá trên máy); A-F1-f |
| Giấy phép Lightweight Charts (Apache-2.0) yêu cầu ghi công | NOTICE và `attributionLogo`; ghi trong `THIRD_PARTY.md` |
| Điều khoản TCBS và FHSC cấm phân phối lại | Chỉ chạy tại 127.0.0.1; không chia sẻ ảnh chụp chứa dữ liệu; USER_MANUAL ghi rõ |
| RS20 chưa có bằng chứng hiệu quả sau phí | F9 ghi kết quả; ADR-007 vẫn ở trạng thái EXPERIMENTAL |
| Lịch sử bị điều chỉnh lại sau cổ tức | `--rebase` có lưu trữ; nhóm "Dữ liệu cần chú ý"; D2 |

## 11. Truy vết tới tiêu chí handoff §14

| Tiêu chí handoff | Đáp ứng ở |
|---|---|
| A01 | đã có |
| A03 | A-F2-a, A-F3-b |
| A04 | F7.2 |
| A05 | F3.1 |
| A06 | F5.2 |
| A15 | F6 |
| A16 | S4 |
| A19 | A-F2-b |
| A20 | nhãn baseline ở F1 |
| A21 | F9 |
| A25 | F3.1 |
| A28 | F3.3 |
