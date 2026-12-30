# SPEC v7: Bàn theo dõi ba khung, tín hiệu trên biểu đồ, điểm báo cáo tài chính (S30–S36)

- **Trạng thái:** đã duyệt và làm xong S30–S36 ngày 29/12/2026. Chỗ làm khác bản đề xuất:
  - **H2:** tín hiệu có báo điện thoại, không sinh kế hoạch mua. F23.6 chỉ còn đúng với xếp hạng, 7 tiêu chí và kế hoạch.
  - **H4:** quy tắc và AI. AI mặc định tắt, chỉ diễn giải các câu đã tính (`analysis/narrate.py`).
  - **H5:** không cần tin tức, nên bỏ F27.1 và F27.3. S35 chỉ còn công cụ vẽ (F27.2).
  - **F24:** đo 14 tổ hợp, không phải 24. "Kém trung bình" xét trước chi phí, "Có lợi thế" xét sau chi phí. Kết quả ở ADR-015.
  - **Các điểm dừng sau S30 và S32** được bỏ theo yêu cầu làm liền mạch.
  - **Bố cục** làm lại cho giống ba ảnh chụp: giá theo nghìn đồng, nhãn tín hiệu là ô chữ vẽ trên biểu đồ, tab Tổng quan đổi thành Kỹ thuật và nhận số liệu phiên, nút ít dùng nằm trong menu Hiển thị, thêm tia và đường dọc (F27.2).
  - **§9:** chủ dự án đồng ý ngày 29/12/2026: bỏ trang Tổng quan (`/` mở Bàn theo dõi; bản tin cuối ngày sang Hộp thư, cảnh báo sao lưu lên Bàn theo dõi) và chuyển `qlib_pipeline.py` vào `research/`.
- **Yêu cầu của chủ dự án:** giao diện và tính năng tương tự trang ATS V2 (ba ảnh chụp ngày 29/12/2026: mã BID, DXG, KLB).
- **Bản chất không đổi:** công cụ phân tích cuối ngày, chạy trên máy của chủ tài khoản. Không đặt lệnh, không khuyến nghị, không hứa lợi nhuận.
- **Người đọc:** chủ dự án (§1 đến §4); người hoặc agent lập trình (§5 đến §10).

## 1. Kết luận của nhóm

1. **Làm được phần lớn, và dùng lại nhiều thứ đã có.** Biểu đồ, giá, độ rộng thị trường, sức mạnh ngành, 21 chỉ số tài chính và danh sách theo dõi đều đã có. Thiếu chủ yếu là bố cục, lớp tín hiệu và điểm báo cáo tài chính.
2. **Tín hiệu chỉ để quan sát, chưa sinh kế hoạch mua.** Đo thử trên quá khứ, "vượt EMA20" không hơn mức trung bình, còn "bật từ đáy" **kém** mức trung bình rõ rệt (§2.3). Nút xanh đẹp không có nghĩa là có lợi thế.
3. **Mỗi tín hiệu phải đi kèm kết quả quá khứ của chính nó.** Đây là điểm bản của mình nên hơn trang mẫu.
4. **Ba thứ không làm được giống hệt:** nhận xét chuyên gia đọc từ thuyết minh báo cáo, số bài trên diễn đàn, và giá chạy trong phiên. Lý do và cách thay ở §2.4.
5. **Học bố cục và ý tưởng, không sao chép.** Không dùng tên, logo, tên nhãn riêng, lời nhận xét hay dữ liệu của ATS V2.

## 2. Căn cứ

### 2.1 Trang mẫu có gì, phần mềm đã có gì

| Phần trên ATS V2 | Hiện trạng của phần mềm | Việc cần làm |
|---|---|---|
| Ba khung cao hết màn hình: danh sách, biểu đồ, hồ sơ mã | Có đủ thành phần, nhưng xếp dọc; phải cuộn mới thấy biểu đồ | Đổi bố cục (S30) |
| Nhóm Lớn, Vừa, Bé, Khác | Chưa có | Thêm (S30) |
| Đèn thị trường, VN-Index, số mã tăng và giảm | Có `market_state`, `day_breadth` | Đưa lên thanh trên cùng (S30) |
| Tìm mã, phím tắt 1 2 3, ↑ ↓, / | Có ô tìm mã, chưa có phím tắt | Thêm vào `board.js` (S30) |
| Hai đường "Dấu chân gần", "Dấu chân xa" | Có SMA20, 50, 200 | Thêm EMA10, EMA20 (S31) |
| Nhãn tín hiệu trên nến, danh sách mã có tín hiệu | Chỉ có nhãn mua, bán của chính bạn | Mới (S31) |
| "Mốc Nổ súng", "Dừng lỗ" | Có đường giá vào và cắt lỗ của kế hoạch | Thêm mốc tham khảo của tín hiệu (S31) |
| Lỏng, Vừa, Chặt | Chưa có | Mức lọc nhãn (S31) |
| Dải xanh đỏ dưới biểu đồ | Chưa có | Trạng thái giá so với EMA20 theo ngày (S31) |
| Điểm BCTC /10, điểm mạnh, điểm yếu, cần kiểm chứng | Có M01–M21, 7 tín hiệu chất lượng | Mới, tính theo quy tắc (S33) |
| Gió ngành, so VN-Index 3 tháng | Có sức mạnh ngành và lợi suất 60 phiên | Ghép lại thành ô (S33) |
| Khối ngoại, S&P 500, dầu Brent, DXY | Chưa có; vnstock có hàm từ nguồn FHSC | Mới (S34) |
| Tin tức | Có 2.874 sự kiện doanh nghiệp đã tải (cổ tức, thưởng, họp cổ đông) | Hiện sự kiện trước (S35) |
| Số bài diễn đàn | Không có nguồn | Không làm |
| Công cụ vẽ | Thư viện biểu đồ không có sẵn | Đường ngang và đường xu hướng (S35) |

### 2.2 Luật của trang mẫu, dò lại từ giá trên máy

Dò bằng cách so nhãn trong ảnh với giá lưu trong `market_daily.sqlite`. Ngày của nhãn trên biểu đồ được đọc theo vị trí trong ảnh.

| Trên ATS V2 | Luật suy ra | Kiểm chứng | Mức tin |
|---|---|---|---|
| Dấu chân xa | EMA20 | BID 24,10; DXG 9,66; KLB 22,12: khớp tới hai số lẻ | Chắc |
| Mốc Nổ súng | Giá trị EMA20, khi giá đang ở dưới | BID, DXG khớp; KLB đang ở trên nên không hiện | Chắc |
| Nổ súng | Phiên đầu đóng cửa trên EMA20 sau khi ở dưới | 7/7 mã có giá ngày 29/12 (CTD, NKG, FTS, MCH, BSI, EVF, VGC); DXG 15/10, 19/10, 04/11; KLB 25/11 | Chắc |
| Rút lui | Phiên đầu đóng cửa dưới EMA20 | DXG 16/10, 26/10, 25/11: 3/3 | Chắc |
| Bẫy đáy hỏng | Đóng cửa dưới đáy của phiên "Bẫy đáy" | BID: đáy 09/12 là 24,00; 22/12 đóng cửa 23,65 | Khá (1 lần) |
| Dấu chân gần | EMA10 | Khớp khi so bằng mắt với đường trên biểu đồ (DXG 9,33); ảnh không in số | Khá |
| Thủng Dấu chân gần | Đóng cửa dưới EMA10 khi còn trên EMA20 | DXG 20/11: 10,95 so với 10,99 | Khá (1 lần) |
| Dừng lỗ | Đáy của phiên tín hiệu (BID 21,90; DXG 8,28), hoặc EMA20 khi đang trong xu hướng tăng (KLB 22,12) | 3/3 | Khá |
| Lớn, Vừa, Bé | Giá trị giao dịch trung bình 20 phiên từ 20, 2 và 0,5 tỷ đồng | Đếm cộng dồn tới 25/12 được 94, 205, 321 mã; trang mẫu là 98, 207, 322 | Khá |
| Bẫy đáy | Dưới EMA20, chạm vùng đáy 20 phiên rồi đóng cửa tăng ở nửa trên của nến | Đúng 7/7 mã ngày 29/12, nhưng DXG 22/12 cũng thỏa mà trang mẫu không gắn nhãn | Thiếu một điều kiện |
| Rình mồi, Vồ mồi, Phục kích, Đuối sức | Chưa dò ra | Các cách thử đều không tách được bốn nhãn này | Chưa biết |

Hệ quả: nhãn chưa dò ra sẽ **có định nghĩa riêng của mình** (§5.2), không giả vờ là giống.

### 2.3 Tín hiệu kiểu này có lợi thế không?

Đo nhanh ngày 29/12/2026: mã HOSE có thanh khoản trung vị từ 10 tỷ đồng, mua ở giá mở cửa phiên sau, bán ở giá mở cửa sau 10 phiên, **chưa trừ chi phí**. "Hơn" là so với trung bình các mã thanh khoản cùng ngày; t trong khoảng ±2 là chưa phân biệt được với may rủi.

| Tín hiệu (định nghĩa gần đúng) | 01/2022–10/2025: hơn, t | Từ 11/2025: hơn, t |
|---|---|---|
| Vượt EMA20 | +0,05%, t = 0,3 | −0,04%, t = −0,2 |
| Vượt EMA20, khối lượng từ 1,5 lần | +0,04%, t = 0,2 | −0,39%, t = −1,1 |
| **Bật từ đáy 20 phiên** | **−1,12%, t = −4,3** | −0,44%, t = −1,4 |
| Chạm EMA10 trong xu hướng tăng | −0,26%, t = −1,4 | −0,14%, t = −0,4 |
| Mất EMA20 | −0,09%, t = −0,5 | −0,05%, t = −0,2 |
| Cao hơn EMA20 trên 15% | +1,02%, t = 1,2 | −0,41%, t = −0,2 |

- Không tín hiệu nào cho thấy lợi thế mua. Mua "bật từ đáy" là tệ nhất, mà ngày 29/12 đây lại là nhãn xuất hiện nhiều nhất trong ảnh (10 trên 24 mã, tính cả BID).
- Giới hạn: phép đo này chỉ gồm mã đang niêm yết trên HOSE, dùng định nghĩa của mình, và chưa phải backtest chính thức. S32 làm lại cho chuẩn.
- Phép đo không nói trang mẫu là vô ích. Người dùng trang đó có thể kết hợp thêm phán đoán mà phép đo không thấy.

### 2.4 Ba thứ không làm giống hệt được

| Phần | Vì sao | Thay bằng |
|---|---|---|
| Nhận xét chuyên gia ("riêng ông … 983,5", "bao nợ xấu 73,4%") | Đọc từ thuyết minh và báo cáo kiểm toán. Nguồn FHSC chỉ có số trên ba bảng chính, không có nợ xấu, nợ nhóm 2 hay tên người vay | Câu nhận xét sinh từ số liệu, theo quy tắc, có ghi số và kỳ |
| Số bài và mức "hô hào" trên diễn đàn | Không có nguồn hợp lệ; tự cào dữ liệu là rủi ro điều khoản | Không làm |
| "Đang xảy ra, chờ đóng cửa" | Cần giá trong phiên; phần mềm chạy sau 15:40 | Tín hiệu luôn là **đã chốt phiên**. Giá trong phiên vẫn để ở [SPEC v5](SPEC-v5-intraday-alerts.md) |

### 2.5 Độ phủ dữ liệu

| Nhóm (trung bình 20 phiên) | Số mã | Giá mỗi ngày hiện nay | Có báo cáo tài chính |
|---|---|---|---|
| Lớn, từ 20 tỷ | 94 | Có | 94/94 |
| Vừa, 2–20 tỷ | 111 | Một phần: lịch 15:40 chỉ tải mã có trung vị từ 3 tỷ | Phần lớn (từ 3 tỷ: 177/185) |
| Bé, 0,5–2 tỷ | 116 | Không | Một phần (từ 1 tỷ: 219/250) |
| Khác, dưới 0,5 tỷ | Còn lại | Không | Hiếm |

Ngày 29/12 có 173 mã tải xong trong 30 phút, khoảng 10 giây một mã. Vì vậy mở rộng độ phủ là câu hỏi về thời gian chờ (H3).

## 3. Quyết định cần chủ dự án

| # | Câu hỏi | Đề xuất của nhóm |
|---|---|---|
| **H1** | Tên nhãn: dùng lại "Nổ súng", "Bẫy đáy"… hay đặt tên riêng? | **Tên riêng, nói thẳng điều đã xảy ra** ("Vượt EMA20"). Đọc là hiểu, và không lấy tên riêng của người khác |
| **H2** | Tín hiệu có được sinh kế hoạch mua và báo điện thoại không? | **Không.** Chỉ hiện trên màn hình. Xem lại sau khi S32 có kết quả |
| **H3** | Tải giá hằng ngày cho nhóm nào? | **Lớn và Vừa** (từ 2 tỷ, khoảng 205 mã, xong khoảng 16:15). Thêm nhóm Bé thì xong khoảng 16:35. Nhóm chưa tải hiện rõ ngày giá cũ |
| **H4** | Nhận xét tài chính: quy tắc hay AI đọc báo cáo? | **Quy tắc trước.** AI đọc thuyết minh là việc riêng: cần tải PDF, tốn phí, và phải có người kiểm lại |
| **H5** | Tin tức lấy từ đâu? | **Sự kiện doanh nghiệp từ FHSC trước.** Tiêu đề báo (RSS) chỉ làm nếu bạn chọn trang báo, và mặc định tắt |

Các giả định đã tự đặt, sửa được khi duyệt: Lỏng/Vừa/Chặt là mức lọc nhãn; giữ mọi trang hiện có; giao diện tiếng Việt; dùng trên màn hình máy tính, điện thoại chỉ cần đọc được.

## 4. Thảo luận của nhóm

**Người dùng.** "Tôi muốn mở lên là thấy hôm nay mã nào có chuyện, bấm vào là thấy biểu đồ và biết công ty tốt hay xấu, không phải cuộn."

**BA.** Màn hình trả lời ba câu, mỗi khung một câu: mã nào đáng nhìn (trái), giá đang làm gì (giữa), công ty và bối cảnh ra sao (phải).

**Product owner.** Giá trị nằm ở S30, S31 và S33. S34, S35 là phần thêm, bỏ được nếu thiếu thời gian.

**Chuyên gia giao dịch.** Nhãn nằm đúng trên nến giúp đọc nhanh. Nhưng "bật từ đáy" khi thị trường yếu là bắt dao rơi; số liệu §2.3 cũng nói vậy.

**Chuyên gia quản trị rủi ro.** Màn hình đẹp dễ làm người ta mua nhiều hơn. Vì vậy: màu nhãn không đồng nghĩa với "nên mua", mỗi nhãn kèm kết quả quá khứ, và dải cảnh báo `SUY GIẢM` không được ẩn.

**Chuyên gia tài chính.** Điểm /10 phải mở ra xem được từng mục. Ngân hàng, chứng khoán, bảo hiểm có thang riêng. Thiếu số thì bỏ mục đó, không cho 0.

**Tech leader.** Giữ kiến trúc: máy chủ dựng HTML, một tệp script, không thêm thư viện, CSP không đổi. Tín hiệu là hàm thuần, dùng chung cho bảng, biểu đồ và backtest.

**Phó giám đốc dự án.** Mỗi lát chạy được riêng. Dừng cho chủ dự án xem sau S30 và sau S32.

| Bất đồng | Kết luận |
|---|---|
| Giống trang mẫu hết mức, hay giữ các nhóm cũ? | Giữ hết nhóm cũ, chuyển vào ô chọn "Nhóm"; mặc định là "Tín hiệu hôm nay" |
| Đèn đỏ có ghi "đứng ngoài" như trang mẫu? | Không. Backtest của mình cho thấy đứng ngoài những phiên yếu không cải thiện lợi nhuận trung bình ([ADR-013](../adr/ADR-013-filter-rs20-x1.md)). Ghi "Thị trường yếu" |
| Ẩn hẳn tín hiệu "bật từ đáy" vì kết quả kém? | Vẫn hiện, nhưng dùng màu trung tính và ghi rõ "quá khứ kém trung bình" |
| Điểm tài chính có vào bộ lọc? | Không. `MF-v1` có nhóm tài chính và đã không đạt |

## 5. Yêu cầu chức năng

### 5.1 F22: Bàn theo dõi ba khung (S30)

```text
┌ Bàn theo dõi │ Tín hiệu │ Thị trường │ Sổ của tôi ▾   ● Đèn  VN-Index  ▲/▼  [Tìm mã /] ┐
├───────────────┬─────────────────────────────────────────┬──────────────────────────────┤
│ Lớn Vừa Bé    │ MÃ  giá  +/-  tên · sàn · GTGD          │ Hồ sơ │ Tín hiệu │ Sự kiện    │
│ Khác          │ Lỏng Vừa Chặt   3T 6T 1N 3N   Ngày Tuần │ Điểm BCTC, từng mục          │
│ Nhóm [▾]      │                                         │ Gió ngành · So VN-Index      │
│ mã  giá  %    │        biểu đồ + nhãn tín hiệu          │ Điểm mạnh                    │
│   [nhãn]      │        khối lượng                       │ Điểm yếu                     │
│ …             │        dải trạng thái EMA20             │ Cần kiểm chứng               │
├───────────────┴─────────────────────────────────────────┴──────────────────────────────┤
│ Dữ liệu ngày … · Phiên TCBS … · Khối ngoại … · dải cảnh báo thu gọn                     │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **F22.1** Từ 1.200 px chiều ngang: ba khung vừa một màn hình, mỗi khung tự cuộn. Hẹp hơn thì khung phải xuống dưới; dưới 800 px thì một cột.
- **F22.2** Nhóm quy mô theo giá trị giao dịch **trung bình** 20 phiên: 20, 2 và 0,5 tỷ đồng. Cổng thanh khoản của bộ lọc vẫn là trung vị 10 tỷ, không đổi.
- **F22.3** Thanh trên: đèn (đỏ `WEAKER`, vàng `MIXED`, xanh `STRONGER`, xám `UNKNOWN`) luôn kèm chữ.
- **F22.4** Cảnh báo **đỏ** hiện có (giá cũ, phiên hết hạn, kênh bị ngắt, `SUY GIẢM`) vẫn thấy được mà không phải cuộn. Cảnh báo thường gộp vào một dòng, mở ra được.
- **F22.5** Bảng nhiều cột có sắp xếp hiện nay chuyển sang trang Tín hiệu; biến động, ngành và độ rộng chuyển sang trang Thị trường. Không bỏ chức năng nào.
- **F22.6** Phím: `/` tìm mã, `↑` `↓` đổi mã, `1` `2` `3` đổi trang. Không có JavaScript thì mọi thứ vẫn dùng được, trừ biểu đồ và phím tắt.
- **F22.7** Mọi trạng thái vẫn nằm trên URL; thêm `z` (quy mô). Đường dẫn cũ vẫn mở đúng.

### 5.2 F23: Tín hiệu (S31)

Tham số là hằng số đi cùng phiên bản `SIG-v1`, chốt trước khi chạy backtest S32.

| Mã | Tên hiển thị | Định nghĩa (tại giá đóng cửa phiên t) | Màu |
|---|---|---|---|
| `S_UP` | Vượt EMA20 | Hôm trước đóng cửa ≤ EMA20, hôm nay > EMA20 | Xanh |
| `S_PULL` | Về EMA10 | EMA10 > EMA20; hôm trước trên EMA20; đáy ≤ EMA10 × 1,01; đóng cửa > EMA10 và tăng | Viền xanh |
| `S_BREAK` | Vượt đỉnh 20 phiên | Đóng cửa > giá cao nhất của 20 phiên trước, và EMA10 > EMA20 | Xanh |
| `S_LOW` | Bật từ đáy | Đóng cửa < EMA20; đáy ≤ đáy 20 phiên trước × 1,005; đóng cửa tăng, ở 40% phía trên của nến | Trung tính |
| `S_LOWFAIL` | Thủng đáy bật | Đóng cửa dưới đáy của `S_LOW` gần nhất, trong 20 phiên | Đỏ |
| `S_WARN` | Dưới EMA10 | Hôm trước ≥ EMA10, hôm nay < EMA10 và vẫn > EMA20 | Viền đỏ |
| `S_DOWN` | Mất EMA20 | Hôm trước đóng cửa ≥ EMA20, hôm nay < EMA20 | Đỏ |
| `S_HOT` | Tăng nóng | Lần đầu cao hơn EMA20 quá 15% | Vàng |

- **F23.1** Một phiên có nhiều tín hiệu thì giữ một, ưu tiên: `S_LOWFAIL`, `S_DOWN`, `S_UP`, `S_BREAK`, `S_LOW`, `S_WARN`, `S_HOT`, `S_PULL`.
- **F23.2** Mức lọc: **Lỏng** hiện tất cả. **Vừa** chỉ giữ tín hiệu tăng có khối lượng từ 1,5 lần trung bình 20 phiên. **Chặt** thêm điều kiện EMA10 > EMA20. Tín hiệu giảm luôn hiện ở cả ba mức.
- **F23.3** Mốc tham khảo trên biểu đồ: EMA20 khi giá đang ở dưới ("Mốc EMA20"); đáy của phiên `S_LOW` hoặc EMA20 ("Mốc sai"). Nếu có kế hoạch mua hoặc vị thế thì dùng đường của kế hoạch, bỏ mốc tham khảo để không có hai mức cắt lỗ.
- **F23.4** Danh sách bên trái: mã có tín hiệu của phiên mới nhất, xếp theo giá trị giao dịch. Đầu danh sách ghi "Đã chốt phiên dd/mm".
- **F23.5** Mã có giá cũ hơn phiên mới nhất không được có "tín hiệu hôm nay".
- **F23.6** Tín hiệu không vào xếp hạng, bảng 7 tiêu chí, kế hoạch hay tin điện thoại (H2).

### 5.3 F24: Kết quả quá khứ của tín hiệu (S32)

- **F24.1** Đo mỗi tín hiệu × ba mức lọc bằng luật khớp lệnh của backtest hiện có: mở cửa t+1, bán mở cửa t+11, giá trần không mua được, phí thuế và trượt giá 25 điểm cơ bản.
- **F24.2** So với trung bình mã đủ điều kiện cùng ngày. Chia ba vùng: phát triển, đã xem, mới, như SPEC v6.
- **F24.3** Nhãn chốt trước, tính trên vùng phát triển, khoảng tin cậy 95%:

| Nhãn | Điều kiện |
|---|---|
| Có lợi thế | Cận dưới > 0 và dương ở ít nhất 4 trên 6 đoạn |
| Kém trung bình | Cận trên < 0 |
| Chưa có bằng chứng | Còn lại, hoặc dưới 100 phiên có tín hiệu |

- **F24.4** Đo 24 tổ hợp cùng lúc thì một tổ hợp "đạt" có thể do may rủi. Báo cáo ghi số lần thử, và "Có lợi thế" cũng chưa đủ để sinh kế hoạch; muốn vậy cần một spec riêng.
- **F24.5** Khung phải hiện một dòng cho tín hiệu của mã, ví dụ: "Bật từ đáy: quá khứ kém trung bình 1,1% sau 10 phiên (3.489 lần)". Lịch 11:00 thứ Bảy tính lại.

### 5.4 F25: Điểm báo cáo tài chính (S33)

Mười mục, mỗi mục 0; 0,5 hoặc 1 điểm. Ngưỡng là `EXPERIMENTAL`.

| # | Doanh nghiệp thường | Ngân hàng |
|---|---|---|
| 1 | Lãi 4 quý > 0 | Lãi 4 quý > 0 |
| 2 | Lãi quý tăng so với cùng kỳ | Như bên |
| 3 | Doanh thu quý tăng so với cùng kỳ | Thu nhập hoạt động tăng |
| 4 | ROE từ 15%: 1; từ 10%: 0,5 | Như bên |
| 5 | Dòng tiền kinh doanh 4 quý > 0 | Thu nhập lãi thuần tăng |
| 6 | Dòng tiền kinh doanh ≥ lãi | Tỷ lệ chi phí trên thu nhập giảm |
| 7 | Biên lãi gộp tăng | Dự phòng trên lợi nhuận trước dự phòng giảm |
| 8 | Nợ/vốn ≤ 1: 1; ≤ 2: 0,5 | Vốn chủ/tài sản ≥ 8%: 1; ≥ 6%: 0,5 |
| 9 | Thanh toán hiện hành ≥ 1 và không giảm | Tiền gửi tăng nhanh hơn cho vay |
| 10 | P/E dương và không cao hơn trung vị ngành | P/B không cao hơn trung vị ngành |

- **F25.1** Mục thiếu số thì bỏ và quy về thang 10. Dưới 7 mục tính được thì ghi "Chưa đủ số liệu", không cho điểm.
- **F25.2** Chữ đi kèm: từ 6 "Khá", từ 4 "Trung bình", dưới 4 "Yếu". Không dùng "Tránh" hay "Nên mua".
- **F25.3** Chứng khoán và bảo hiểm: dùng mục 1, 2, 3, 4, 8, 10; ngưỡng tối thiểu là 5 mục.
- **F25.4** Điểm mạnh và điểm yếu: tối đa 3 câu mỗi bên, sinh từ các mục trên, luôn có số và kỳ. Ví dụ: "Lãi quý 3/2026 tăng 39,9% so với cùng kỳ".
- **F25.5** "Cần kiểm chứng" lấy từ các cờ đã có: số cổ phiếu đổi, báo cáo cũ, giá đã điều chỉnh sau kỳ, nợ/vốn cao, lãi không đi cùng tiền. Với ngân hàng luôn có câu "Nguồn không có nợ xấu và nợ nhóm 2; xem thuyết minh".
- **F25.6** Ô bối cảnh: gió ngành (Thuận, Trung tính, Ngược theo trung vị RS20 của ngành, ngưỡng ±2%); mã so với VN-Index 60 phiên, tính theo điểm phần trăm.
- **F25.7** Điểm không vào bộ lọc. Tab đầy đủ M01–M21 giữ nguyên.

### 5.5 F26: Dải bối cảnh (S34) và F27: Sự kiện, công cụ vẽ (S35)

- **F26.1** Sau khi tải giá, đọc thêm: khối ngoại VN-Index, S&P 500, dầu Brent, DXY. Mỗi số kèm ngày. Lỗi hoặc thiếu thì hiện "—", không làm hỏng lần chạy.
- **F26.2** Trước khi viết: gọi thử từng mã trên FHSC, ghi lại mã nào có thật. Không có thì bỏ mục đó.
- **F27.1** Tab Sự kiện: cổ tức, thưởng, quyền mua, họp cổ đông của mã; sắp tới xếp trước. Biểu đồ có dấu nhỏ ở ngày giao dịch không hưởng quyền.
- **F27.2** Công cụ vẽ: đường ngang, đường xu hướng, xóa một, xóa hết. Lưu trong trình duyệt theo từng mã; không vào bản sao lưu.
- **F27.3** RSS báo chí chỉ làm khi H5 được chọn khác đề xuất.

## 6. Thiết kế kỹ thuật

### 6.1 Luồng xử lý thay đổi

```text
15:40  refresh: chỉ số, theo dõi, đang nắm, mã từ 2 tỷ            [đổi ngưỡng: H3]
        → tải bối cảnh thế giới, khối ngoại                       [mới: S34, được phép lỗi]
        → snapshot: đặc trưng + EMA10/20, quy mô, TÍN HIỆU, ĐIỂM  [đổi: S31, S33]
        → bộ lọc RS20-SMA20 → kế hoạch → bản tin → sao lưu        [KHÔNG ĐỔI]
Thứ Bảy 11:00  backtest bộ lọc → ĐO TÍN HIỆU                       [thêm: S32]
Màn hình  đọc ảnh chụp mới nhất; biểu đồ gọi cùng hàm signals      [đổi: S30, S31]
```

Không cần nâng cấp cơ sở dữ liệu: tín hiệu, quy mô và điểm nằm trong `metrics_json`, bối cảnh nằm trong `market_context.payload_json`, kết quả đo nằm trong `backtest_run.summary_json`. Ảnh chụp cũ không có các trường này vẫn phải hiện được.

### 6.2 Tệp thay đổi

| Tệp | Loại | Thay đổi | Lát |
|---|---|---|---|
| `ui/board.py` | Sửa | Bố cục ba khung, danh sách theo quy mô, thanh trên, thanh dưới | S30 |
| `ui/panel.py` | Mới | Khung phải. Chuyển `_overview`, `_commentary`, `_financials`, `fin_bars` từ `board.py` sang | S30 |
| `ui/market.py` | Mới | Trang Thị trường. Chuyển `_cards`, `_side`, `_sectors` từ `board.py` sang | S30 |
| `ui/app.py` | Sửa | Đường `/signals`, `/market`; tham số `z`; dữ liệu cho hồ sơ | S30–S33 |
| `ui/views.py` | Sửa | Thanh điều hướng bốn mục, các trang cũ vào "Sổ của tôi" | S30 |
| `ui/static/board.js` | Sửa | Phím tắt, EMA, nhãn, mức lọc, dải trạng thái; công cụ vẽ | S30, S31, S35 |
| `analysis/signals.py` | Mới | `SIG-v1`: hàm thuần, nhận nến, trả tín hiệu từng phiên | S31 |
| `analysis/features.py` | Sửa | `ema_10`, `ema_20`, trung bình giá trị giao dịch 20 phiên | S31 |
| `analysis/chart.py` | Sửa | EMA, nhãn, mốc và dải trạng thái trong `/api/bars` | S31 |
| `analysis/snapshot.py` | Sửa | Ghi quy mô, tín hiệu, điểm; thêm nhóm `signal` | S30, S31, S33 |
| `backtest/signals.py` | Mới | Đo tín hiệu, dùng luật khớp lệnh sẵn có | S32 |
| `backtest/report.py`, `cli.py` | Sửa | Bảng kết quả; chạy cùng `backtest run` | S32 |
| `analysis/scorecard.py` | Mới | Điểm /10 và các câu nhận xét | S33 |
| `ingest/refresh.py` | Sửa | Ngưỡng 2 tỷ; gọi bước tải bối cảnh | S30, S34 |
| `scripts/context/fetch.py` | Mới | Chạy trong môi trường vnstock, như `scripts/fundamentals/fetch.py` | S34 |
| `docs/USER_MANUAL.md`, `docs/adr/ADR-015` | Sửa, mới | Hướng dẫn màn hình; quyết định "tín hiệu chỉ quan sát" | S31, S32 |

**Không động vào:** `analysis/factors.py`, `plans/`, `sizing/`, `holdings/`, `alerts/`, `backup/`, `storage/schema.py`.

### 6.3 Ràng buộc giữ nguyên

- Chỉ phục vụ `127.0.0.1`, không tải gì từ mạng khi mở trang, CSP không đổi, không cookie.
- Bảng màu hiện tại và tương phản tối thiểu 4,5:1. Màu không bao giờ là tín hiệu duy nhất.
- Ghi công TradingView Lightweight Charts vẫn hiện.
- Dữ liệu TCBS và FHSC chỉ dùng trên máy này.

## 7. Tiêu chí nghiệm thu

| # | Cho / Khi / Thì |
|---|---|
| A-F22-a | Màn hình 1.440 × 900, mở một mã, thì thấy danh sách, biểu đồ và điểm mà không cuộn trang |
| A-F22-b | Giá cũ hoặc phương pháp `SUY GIẢM`, thì cảnh báo đỏ thấy được mà không cuộn |
| A-F22-c | Mở đường dẫn cũ `/board?g=near&t=FPT`, thì vẫn đúng nhóm và mã |
| A-F22-d | Tắt JavaScript, thì danh sách, hồ sơ và tìm mã vẫn dùng được |
| A-F22-e | Tổng số mã của bốn nhóm quy mô bằng số mã trên bảng |
| A-F23-a | Giá thật của DXG, thì `S_UP` ở 15/10, 19/10, 04/11 và `S_DOWN` ở 16/10, 26/10, 25/11 năm 2026 |
| A-F23-b | EMA20 ngày 29/12/2026 của BID, DXG, KLB là 24,10; 9,66; 22,12 |
| A-F23-c | Cắt dữ liệu ở ngày t, thì tín hiệu ngày t giống khi có đủ dữ liệu, trên 20 ngày ngẫu nhiên |
| A-F23-d | Tín hiệu trên bảng trùng nhãn cuối cùng trên biểu đồ |
| A-F23-e | Mã có giá cũ, thì không nằm trong "Tín hiệu hôm nay" |
| A-F23-f | Bật tín hiệu, thì ứng viên, kế hoạch và tin điện thoại không đổi so với trước |
| A-F24-a | Dữ liệu ngẫu nhiên, thì không tín hiệu nào được "Có lợi thế" một cách hệ thống |
| A-F24-b | Dữ liệu giả có lợi thế cài sẵn, thì phép đo tìm ra |
| A-F25-a | Mục thiếu số, thì bị bỏ khỏi thang, không bị tính 0 |
| A-F25-b | Mỗi câu điểm mạnh, điểm yếu, thì có số và kỳ khớp với tab M01–M21 |
| A-F26-a | Nguồn bối cảnh lỗi, thì lần chạy vẫn hoàn thành và ô đó hiện "—" |
| A-CHUNG | Mọi kiểm thử cũ vẫn đạt; không có tên trang mẫu trong mã nguồn |

Kiểm thử mới: `test_signals.py`, `test_signal_backtest.py`, `test_scorecard.py`, `test_context_fetch.py`. Cập nhật: `test_board`, `test_ui`, `test_ui_theme`, `test_snapshot`, `test_features`, `test_ingest`. Ca A-F23-a và A-F23-b chép giá thật cần thiết vào tệp kiểm thử, không đọc cơ sở dữ liệu.

## 8. Thứ tự

| Lát | Nội dung | Phụ thuộc | Xong khi |
|---|---|---|---|
| **S30** | Bố cục ba khung, quy mô, ngưỡng tải giá, phím tắt | H3 | A-F22-a đến e. **Điểm dừng để chủ dự án xem** |
| **S31** | Tín hiệu, EMA, nhãn trên biểu đồ | S30, H1 | A-F23-a đến f |
| **S32** | Đo tín hiệu, dòng kết quả quá khứ | S31 | A-F24-a, b. **Điểm dừng: xem số rồi mới bàn tiếp H2** |
| **S33** | Điểm BCTC, điểm mạnh, điểm yếu, ô bối cảnh | S30, H4 | A-F25-a, b |
| **S34** | Dải bối cảnh thế giới, khối ngoại | S30 | A-F26-a |
| **S35** | Sự kiện, công cụ vẽ | S30, H5 | Kiểm thử đạt |
| **S36** | Cả nhóm rà soát lại và dọn code (§9) | Các lát trên | Kiểm thử đạt |

Sau mỗi lát, nhóm tự rà soát và sửa trước khi sang lát sau, như ở SPEC v6.

## 9. Rà soát code: phần thừa và khó bảo trì

Quét tự động toàn bộ `src/` và `scripts/` ngày 29/12/2026: không có import thừa.

| Phần | Phát hiện | Đề xuất |
|---|---|---|
| `ui/board.py` (508 dòng) | Gộp bố cục, danh sách, thị trường và tài chính; S30 sẽ làm phình thêm | Tách `panel.py`, `market.py` ngay ở S30 |
| Trang Overview | Trùng phần lớn với Bảng quyết định | Ở S36: gộp phần còn riêng vào Sổ của tôi, chuyển hướng đường dẫn cũ. **Hỏi trước khi bỏ** |
| `ui/views.py` | Nửa tiếng Anh, nửa tiếng Việt | Việt hóa nhãn ở S36 |
| `scripts/scan/qlib_pipeline.py` | 8 hàm và hằng chỉ còn kiểm thử và notebook dùng | Hồ sơ nghiên cứu. Giữ, hoặc chuyển vào `research/` cùng kiểm thử. **Hỏi trước** |
| `ui/app.py::_p_journal` | `import json` lặp lại trong hàm | Xóa ở S36 |
| `commentary.FORBIDDEN`, `CODES`, `views.TEXT_TOKENS`, `BACKGROUNDS` | Chỉ kiểm thử dùng, có chủ đích | Giữ |
| `fundamentals.metrics` (129 dòng), `snapshot.build` (97), `sizing.size_position` (235) | Dài, đã kiểm thử | Không viết lại; phần mới đặt ở tệp mới |
| Bảng `fin_obs`, `forecast` | Rỗng | Giữ; xóa cần nâng cấp cơ sở dữ liệu mà không có lợi ích |

## 10. Rủi ro

| Rủi ro | Xử lý |
|---|---|
| Nhãn đẹp làm chủ dự án mua theo tín hiệu không có lợi thế | F24.5, H2, màu trung tính cho `S_LOW`, giữ dải `SUY GIẢM` |
| Sao chép sản phẩm của người khác | Tên, lời văn và định nghĩa riêng; không cào dữ liệu trang mẫu; kiểm thử chặn tên trang mẫu |
| Dò tham số cho tới khi đẹp | `SIG-v1` chốt trước S32; đếm số lần thử |
| Điểm /10 bị hiểu là khuyến nghị | Mở được từng mục, nhãn mô tả, không vào bộ lọc |
| Đổi bố cục làm mất chức năng quen | F22.5, A-F22-c; dừng cho xem sau S30 |
| Tải thêm mã làm bản tin đến muộn | H3 chỉ thêm khoảng 5 phút; giới hạn lịch là 2 giờ |
| Khóa FHSC hết hạn 24/01/2027 | Đã có nhắc; S34 lỗi thì hiện "—" |
| Mã lệch giá sau điều chỉnh (29/12: GEE, NTP, SHB) không có nến mới | F23.5: không có tín hiệu hôm nay; hiện ở nhóm "Dữ liệu cần chú ý" |
