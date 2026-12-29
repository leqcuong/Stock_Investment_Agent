# SPEC v6: Bộ lọc đa yếu tố, kiểm nghiệm tự động và học máy (S21–S29)

- **Trạng thái:** S21 đến S29 xong ngày 2026-12-29. Kết quả: `MF-v1` và học máy **không đạt**; bộ lọc đang chạy là `RS20-SMA20` (cổng thị trường và rủi ro từng mã chỉ cảnh báo; chủ dự án bỏ 5 điều kiện loại trừ ngày 29/12/2026, [ADR-014](../adr/ADR-014-exclusions-only-noted.md)), trạng thái `SUY GIẢM`. Số liệu và lý do: [ADR-013](../adr/ADR-013-filter-rs20-x1.md); xem thêm §12.
- **Yêu cầu của chủ dự án:** nâng cấp thẳng bộ lọc hiện tại, không chạy song song hai bản; lọc theo kỹ thuật, thị trường, ngành và tài chính; có backtest tự động; làm học máy nếu cần; được lấy thêm dữ liệu.
- **Dựa trên:** [R04](../../research/findings/R04_findings.md) (phụ lục B, C), [R06](../../research/findings/R06_findings.md), [R07](../../research/findings/R07_findings.md), [R08](../../research/findings/R08_findings.md), [ADR-002](../adr/ADR-002-build-simulator-splitter-registry.md), [ADR-007](../adr/ADR-007-baseline-and-ml-methodology.md), [ADR-008](../adr/ADR-008-financial-data-policy.md), [ADR-009](../adr/ADR-009-eod-execution-simulation.md).
- **Bản chất:** công cụ phân tích cho chính chủ tài khoản. Không đặt lệnh, không khuyến nghị, không hứa lợi nhuận.
- **Người đọc:** chủ dự án (§1 đến §4); người hoặc agent lập trình (§5 đến §11).

## 1. Kết luận của nhóm

1. **Thay quy tắc RS20 + SMA20 bằng điểm tổng hợp ba nhóm** (kỹ thuật, ngành, tài chính), cộng một lớp loại trừ rủi ro và một cổng thị trường. Mỗi thời điểm chỉ có **một** phương pháp chạy thật. RS20 chỉ còn là đường so sánh trong backtest.
2. **Làm backtest trước, đổi bộ lọc sau.** Nếu đổi trước thì không biết bản mới tốt hơn hay tệ hơn.
3. **Backtest dùng lại chính các hàm của phần mềm**, không viết bản thứ hai bằng pandas. Đo thật: 0,22 ms cho một mã một phiên, nên chạy cả lịch sử ước tính vài phút.
4. **Học máy làm sau cùng (S28)** và chỉ thay điểm tổng hợp khi vượt qua tiêu chí đã chốt từ trước.
5. **Phải sửa việc tải giá hằng ngày.** Lịch 15:40 hiện chỉ tải chỉ số và mã theo dõi, nên bộ lọc nào cũng sẽ thiếu dữ liệu (§2.3, G1).

## 2. Căn cứ

### 2.1 Quy tắc hiện tại không cho thấy lợi thế

R04 phụ lục C, 5 mã đứng đầu mỗi phiên, giữ 10 phiên, **chưa trừ chi phí**, so với trung bình các mã đủ điều kiện:

| Cách chọn | Phát triển (504 phiên) | Kiểm tra (241 phiên, 10/2025–11/2026) |
|---|---|---|
| RS20 + SMA20 (đang dùng) | +1,00%, t = 1,7 | **−0,54%**, t = −0,6 |
| LightGBM, 23 đặc trưng | +1,45%, t = 4,2 | +0,67%, t = 1,5 |

Tương quan hạng của riêng mức tăng 20 phiên là **âm** ở cả hai giai đoạn (−0,011 và −0,029). Vì vậy bản mới không dùng `ret_20` làm điểm cộng.

Cần đọc thận trọng: +0,67% trừ chi phí giả định 0,4% còn khoảng +0,27%. Trung bình nhóm đủ điều kiện trong giai đoạn này là −0,49%, nên lợi nhuận tuyệt đối sau chi phí vẫn âm nhẹ.

### 2.2 Từng nhóm yếu tố: research nói gì, bản mới làm gì

| Nhóm | Bằng chứng trong research | Quyết định |
|---|---|---|
| **Kỹ thuật** | Đà tăng 6 tháng có lợi nhuận trên HOSE 2007–2015 (R06 P02). Gần đỉnh 52 tuần có bằng chứng ở nước ngoài (P11) | Hai yếu tố: đà tăng 120 phiên bỏ 20 phiên cuối; khoảng cách tới đỉnh 52 tuần |
| **Ngành** | Đà tăng của ngành giải thích nhiều đà tăng cổ phiếu (P12, nước ngoài). Chưa có nghiên cứu Việt Nam | Một yếu tố: sức mạnh 60 phiên của ngành |
| **Tài chính** | E/P tốt hơn P/B (t khoảng 2,08). Điểm F dương trong hai nghiên cứu Việt Nam, chưa trừ chi phí. ROE, ROA yếu (R07 §6) | Hai yếu tố: E/P và điểm F rút gọn 7 tín hiệu; cộng điều kiện loại trừ |
| **Thị trường** | Đà tăng phụ thuộc trạng thái thị trường (P03). R06 khuyên **không** chặn mua vì ngưỡng chưa kiểm chứng | Không cộng điểm. Chỉ giới hạn số kế hoạch, và phải được backtest xác nhận (E2) |

Chưa có nghiên cứu nào kiểm chứng **cả tổ hợp** này. Mọi ngưỡng mới đều mang nhãn `EXPERIMENTAL`.

### 2.3 Hiện trạng và khoảng trống

**Đã có, dùng lại được:** giá ngày 2020–2026 gồm 204 mã đã hủy niêm yết có giá; `stock_features`, `rs_eligibility`, `percentiles`; hàm tính kết quả kế hoạch `plans/results.py::evaluate`; hàm chia tập và thống kê trong `scripts/scan/qlib_pipeline.py`; 21 chỉ số tài chính M01–M21; bảng `model_registry`.

| # | Khoảng trống | Hậu quả |
|---|---|---|
| G1 | `refresh` mặc định chỉ tải chỉ số và mã theo dõi. Lần tải toàn bộ ngày 25/12 mất khoảng 6 giờ | Lịch tự động không đủ 80% mã thanh khoản có giá mới, không lập kế hoạch |
| G2 | Mới có báo cáo tài chính của 18 mã; cần khoảng 403 mã từng đủ thanh khoản từ 2022 | Không chấm và không backtest được nhóm tài chính |
| G3 | Nguồn không có **ngày công bố** báo cáo | Dễ dùng số liệu trước khi thị trường biết |
| G4 | Giá là giá **đã điều chỉnh**. P/E quá khứ tính bằng giá này sẽ thấp giả tạo | E/P trong backtest sai nếu chưa dựng lại giá gốc |
| G5 | Ngưỡng phân vị nằm ở hai nơi: hằng số trong `features.py` và `sizing.min_percentile`. Sửa cấu hình thì kế hoạch đổi mà bảng không đổi | Màn hình và kế hoạch lệch nhau |
| G6 | `config_hash` của lần chạy chỉ gồm `sell_rules` | Không truy được kế hoạch sinh ra từ phiên bản bộ lọc nào |
| G7 | Hai kiểm thử lỗi khi máy có biến `AIS_VNSTOCK__SOURCE`, `AIS_FUNDAMENTALS__SOURCE`. Bỏ biến thì đạt | Báo lỗi giả, che lỗi thật |

## 3. Quyết định cần chủ dự án

| # | Câu hỏi | Đề xuất của nhóm |
|---|---|---|
| **E1** | Nếu điểm mới **không** đạt tiêu chí §6.4 thì sao? | Không đổi phần xếp hạng, báo lại kết quả. Lớp loại trừ rủi ro và cổng thị trường vẫn đưa vào |
| **E2** | Thị trường yếu thì tối đa mấy kế hoạch mỗi phiên? | `STRONGER` 5, `MIXED` 3, `WEAKER` 0. Nếu backtest cho thấy cổng này làm kết quả tệ hơn thì chỉ cảnh báo |
| **E3** | Trọng số ba nhóm? | Bằng nhau. Chưa có căn cứ để chọn khác, và dò trọng số dễ khớp quá khứ |
| **E4** | Mã thiếu báo cáo tài chính? | Vẫn xếp hạng, nhóm tài chính nhận 50 điểm và có cờ cảnh báo |
| **E5** | Cho phép tải thêm dữ liệu ở §5.1? | Có. Chạy ban đêm, dùng khóa FHSC và phiên TCBS sẵn có |
| **E6** | Phí giao dịch thật của bạn? | Cần số thật. Chưa có thì dùng 0,15% mỗi chiều và thuế bán 0,1% |
| **E7** | Tạo môi trường Python riêng cho học máy (LightGBM, scikit-learn)? | Có, `.venv-research`, tách khỏi ứng dụng và khỏi vnstock |

**Đã chốt ngày 28/12/2026, trước khi xem bất kỳ kết quả nào:** E1 và E2 theo đề xuất, E5 có, E6 dùng mức tạm (0,15% mỗi chiều, thuế bán 0,1%). E3 và E4 theo đề xuất. E7 chỉ cần trước S28.

**Quy tắc cho E2:** cổng thị trường được giữ khi, trên sáu đoạn của vùng phát triển (HOSE, trượt giá 25 điểm), lợi nhuận ròng trung bình **và** mức sụt giảm lớn nhất đều không tệ hơn khi bỏ cổng. Nếu không thì chỉ cảnh báo. Xét trên cách xếp hạng được chọn: `MF-v1` nếu đạt §6.4, nếu không thì RS20 kèm loại trừ.

## 4. Thảo luận của nhóm

**Người dùng.** "Tôi muốn ít mã hơn nhưng đáng xem hơn, và biết vì sao mã đó lọt vào."

**BA.** Mỗi mã phải trả lời được ba câu: qua hoặc trượt lớp nào, điểm từng nhóm bao nhiêu, thiếu dữ liệu gì.

**Chuyên gia tài chính.** Loại công ty đang lỗ hoặc âm vốn là hợp lý. Ngân hàng, chứng khoán, bảo hiểm không có đủ dòng để tính điểm F, nên dùng E/P và ROE, so trong cùng nhóm.

**Chuyên gia giao dịch.** KLB đứng đầu ngày 25/12 với RSI 98 và giá cách SMA20 4,2 lần ATR. Cần lớp chống mua đuổi.

**Chuyên gia quản trị rủi ro.** Nguy hiểm nhất là backtest đẹp do nhìn trước tương lai. Phải có kiểm thử cắt dữ liệu: tính trên dữ liệu tới ngày t phải ra đúng kết quả như khi có cả tương lai.

**Tech leader.** Một định nghĩa yếu tố duy nhất, dùng chung cho chạy hằng ngày và backtest. Ứng dụng giữ Python thuần; thư viện nặng chỉ ở môi trường học máy.

**Product owner.** Không làm: tự dò tham số, tin tức và mạng xã hội, khối ngoại và tự doanh (để dành sau v6), danh mục nhiều chiến lược.

**Phó giám đốc dự án.** Tải dữ liệu chạy ban đêm, không chặn việc viết backtest. S28 chỉ bắt đầu khi S25 có báo cáo.

| Bất đồng | Kết luận |
|---|---|
| Chủ dự án muốn đổi ngay; quản trị rủi ro muốn chạy song song 63 phiên | Không chạy song song. Đổi thẳng khi đạt §6.4, rồi theo dõi sức khỏe phương pháp hằng tuần (F21) |
| Thêm nhiều bộ lọc cứng hay chấm điểm? | Bộ lọc cứng chỉ cho rủi ro rõ ràng. Phần còn lại chấm điểm, vì mỗi điều kiện cứng làm mất thêm mã và thêm một tham số để khớp quá khứ |
| Dùng học máy luôn vì có kết quả tốt nhất? | Chưa. t = 1,5 trên giai đoạn kiểm tra là chưa đủ, và chưa trừ chi phí |

## 5. Yêu cầu chức năng

### 5.1 F17: Dữ liệu (S21, S22)

- **F17.1** `refresh` hằng ngày tải thêm **mã thanh khoản**: giá trị giao dịch trung vị 20 phiên từ 3 tỷ đồng, cộng mã đang giữ và thiết lập đang mở. Ngày 25/12 có 171 mã, ở nhịp 10 giây một lượt là khoảng 30 phút. Lấy 3 tỷ thay vì 10 tỷ để không bỏ sót mã đang tăng thanh khoản.
- **F17.2** Tải toàn bộ vẫn là lệnh `refresh --all`, khuyến nghị cuối tuần.
- **F17.3** Vì lần chạy kết thúc khoảng 16:15, giờ kiểm tra phiên TCBS của lệnh nhắc đổi từ 16:00 thành 17:00.
- **F17.4** Báo cáo tài chính: `ai-scanner fundamentals --liquid` tải mã từng đủ thanh khoản từ 2022. Khoảng 403 mã × 75 giây là khoảng 8,5 giờ, chia nhiều đêm và chạy tiếp được. Khóa FHSC cần đổi trước 24/01/2027.
- **F17.5** Sự kiện doanh nghiệp (cổ tức, thưởng, quyền mua) từ FHSC vào bảng mới, chỉ ghi thêm. Dùng để dựng lại giá gốc cho E/P quá khứ (G4). Đã thử 5 mã ngày 28/12/2026: sự kiện chỉ có từ khoảng đầu 2023; quyền mua **không có giá phát hành**, tỷ lệ chỉ nằm trong tiêu đề. Vì vậy E/P quá khứ chỉ tính cho đoạn sau quyền mua gần nhất của mỗi mã, hoặc phải ước lượng giá phát hành (chốt ở S23).
- **F17.6** Báo cáo được coi là **đã biết** sau ngày kết thúc quý 60 ngày (quý 1 đến quý 3) hoặc 105 ngày (quý 4). Nếu ngày hệ thống thấy lần đầu muộn hơn và quý đó phát sinh sau khi bắt đầu thu thập thì dùng ngày thấy lần đầu. Mọi số liệu quá khứ mang cờ `PROXY_AVAILABILITY`.

### 5.2 F18: Bộ lọc mới `MF-v1` (S23, S26)

**Lớp 1, đủ điều kiện:** giữ nguyên như hiện nay (đủ 21 phiên, có giao dịch, giá hợp lệ, thanh khoản từ 10 tỷ đồng).

**Lớp 2, loại trừ rủi ro.** Trượt một điều là không thành ứng viên; mã vẫn hiện trên bảng kèm lý do.

| Mã | Điều kiện loại | Nhóm |
|---|---|---|
| `X1_LOSS` | Lợi nhuận cổ đông mẹ 4 quý gần nhất ≤ 0 | Tài chính |
| `X2_NEG_EQUITY` | Vốn chủ sở hữu ≤ 0 | Tài chính |
| `X3_VOLATILE` | ATR14 trên 12% giá (bằng `sizing.stop_max_pct`) | Kỹ thuật |
| `X4_CEILING` | Phiên tín hiệu đóng cửa ở giá trần | Kỹ thuật |
| `X5_EXTENDED` | Giá cao hơn SMA20 quá 4 × ATR14 | Kỹ thuật |

Thiếu dữ liệu tài chính thì **không** bị loại vì X1, X2, nhưng có cờ `FIN_UNKNOWN`.

**Lớp 3, chấm điểm 0–100.** Mỗi yếu tố đổi thành phân vị trong nhóm đủ điều kiện, lấy trung bình trong nhóm, rồi trung bình ba nhóm.

| Nhóm | Yếu tố | Cách tính |
|---|---|---|
| Kỹ thuật | T1 đà tăng trung hạn | `close[t−20] / close[t−120] − 1` |
| | T2 gần đỉnh 52 tuần | `close / hi_52w − 1`, cần đủ 250 phiên |
| Ngành | N1 sức mạnh ngành | Trung vị `ret_60` của các mã cùng ngành ICB cấp 2, một giá trị chung cho cả ngành (bỏ chính mã đó ra thì mã mạnh lại nhận điểm thấp hơn mã yếu cùng ngành). Ngành dưới 5 mã nhận 50 điểm và cờ `SECTOR_SMALL` |
| Tài chính | F1 lợi suất lợi nhuận | E/P = lợi nhuận cổ đông mẹ 4 quý / vốn hóa. Vốn hóa = vốn hóa cuối năm trước của nguồn × giá điều chỉnh hôm nay / giá điều chỉnh cuối năm đó. Lỗ thì nhận 0 điểm |
| | F2 chất lượng | Tỷ lệ tín hiệu F đạt trên số tín hiệu tính được (7 tín hiệu, cần ít nhất 5). Ngân hàng, chứng khoán, bảo hiểm thay bằng ROE, so trong nhóm tài chính |

Yếu tố thiếu dữ liệu thì bỏ khỏi trung bình của nhóm; cả nhóm thiếu thì nhận 50 và có cờ.

**Lớp 4, chọn:** điểm từ phân vị 90 trở lên **và** giá đóng cửa trên SMA20 (giữ C1).

**Lớp 5, cổng thị trường:** giới hạn số kế hoạch theo E2. Mã vẫn hiện ở nhóm Ứng viên, kèm dòng "không lập kế hoạch vì thị trường yếu".

- **F18.1** Tham số là hằng số đi cùng mã phiên bản `MF-v1`, không nằm trong tệp cấu hình. Đổi tham số nghĩa là đổi phiên bản.
- **F18.2** Mỗi lần chạy và mỗi kế hoạch ghi phiên bản phương pháp. `config_hash` gồm cả `sizing` và `analysis` (G6).
- **F18.3** Danh sách theo dõi dùng cùng điều kiện với nhóm Ứng viên.
- **F18.4** Bảng quyết định hiện điểm ba nhóm, lý do loại và cờ thiếu dữ liệu. Bảng 7 tiêu chí: C2 đổi thành "Điểm tổng hợp từ phân vị 90", thêm C8 "Không vướng loại trừ rủi ro". Cột RS20 vẫn giữ để tham khảo.
- **F18.5** Kế hoạch đã lưu trước khi đổi giữ nguyên, không tính lại.

### 5.3 F19: Backtest (S24, S25)

```powershell
ai-scanner backtest run                     # phương pháp đang dùng và đường so sánh RS20
ai-scanner backtest run --method mf-v1      # một phương pháp
ai-scanner backtest run --ablation          # bỏ lần lượt từng nhóm và từng lớp
ai-scanner backtest report                  # kết quả gần nhất
```

- **F19.1** Với mỗi phiên quá khứ t: chỉ dùng dữ liệu tới t, chạy đúng hàm lọc của chạy hằng ngày, rồi mô phỏng kế hoạch.
- **F19.2** Vào lệnh ở giá mở cửa t+1 nếu không vượt giá trần kế hoạch (1,02 × giá đóng cửa). Ra lệnh ở giá mở cửa t+11. Dùng lại `evaluate`.
- **F19.3** Mở cửa ở giá trần thì coi là **không mua được**; mở cửa ở giá sàn vào ngày bán thì **dời sang phiên sau**. Mã hủy niêm yết khi đang giữ được tính 50% giá cuối (ADR-009) và đếm riêng.
- **F19.4** Chi phí: phí và thuế từ `sizing`, cộng trượt giá 0, 10, 25 và 50 điểm cơ bản mỗi chiều. Kết luận dùng mức **25**.
- **F19.5** Kết quả chính là HOSE. HNX báo riêng; UPCoM chỉ đếm (ADR-009).
- **F19.6** Báo cáo gồm: lợi nhuận trung bình sau chi phí; vượt trội so với trung bình nhóm đủ điều kiện và khoảng tin cậy 95%; so với RS20 và VNINDEX; tỷ lệ thắng; mức sụt giảm lớn nhất của danh mục chia 10 phần gối đầu; vòng quay; số lệnh không khớp; kết quả theo năm, theo trạng thái thị trường và theo ngành.
- **F19.7** Báo cáo luôn chia ba vùng và ghi rõ: **phát triển** (tới 30/10/2025), **đã xem** (31/10/2025–05/11/2026, không dùng làm bằng chứng mới), **mới** (từ 06/11/2026).
- **F19.8** Mỗi lần chạy thêm một dòng không sửa được vào `backtest_run`: phiên bản, tham số, dữ liệu tới ngày, số cấu hình đã thử. Chi tiết từng lệnh ở `data/backtests/<id>.json`.
- **F19.9** Nhóm tài chính có hai bản kết quả, có và không có F1, F2, vì dữ liệu quá khứ là số đã sửa lại và ngày công bố là ước lượng.

### 5.4 F20: Học máy (S28)

| Bước | Nội dung |
|---|---|
| 1. Đặc trưng | 13 đặc trưng của R08, cộng N1, F1, F2. Tính bằng hàm chung, xuất ra tệp cho môi trường học máy |
| 2. Nhãn | Hạng theo ngày của lợi nhuận mở cửa t+1 đến mở cửa t+11, sau chi phí (R08) |
| 3. Chia tập | 6 đoạn × 126 phiên, huấn luyện mở rộng, bỏ các nhãn chồng lấn. Dùng lại `purged_folds` |
| 4. Mô hình | 3 Ridge và 4 LightGBM đúng cấu hình R08. **Tối đa 12 cấu hình**, không dò tự động |
| 5. Chọn | Chọn trên vùng phát triển. LightGBM không hơn Ridge rõ ràng thì lấy Ridge |
| 6. Kiểm tra | Chấm vùng "đã xem" một lần để tham khảo; bằng chứng mới lấy từ vùng "mới" |
| 7. Vận hành | Huấn luyện lại mỗi 63 phiên. Lưu mã băm và thẻ mô hình vào `model_registry` |

- **F20.1** Mô hình chỉ **thay điểm ở lớp 3**. Lớp loại trừ và cổng thị trường giữ nguyên.
- **F20.2** Đạt §6.4 so với `MF-v1` thì thay thẳng. Khi thiếu tệp mô hình hoặc dự báo lỗi, tự quay về `MF-v1` và ghi rõ trong bản tin.
- **F20.3** Không hiển thị "xác suất thắng".
- **F20.4** *Chốt 28/12/2026, trước khi có kết quả:* so với **phương pháp đang dùng sau S25** (không cố định là MF-v1), cùng loại trừ và cùng cổng; nếu phương pháp đó có cổng thì bản bỏ cổng của cả hai bên cũng phải đạt. Mô hình được chọn và được chấm trên cùng vùng phát triển nên kết quả hơi lạc quan: đạt ở đây là điều kiện cần, vùng "mới" mới là xác nhận. Đường dự báo hằng ngày, `model_registry` và cơ chế quay về (F20.2) **chỉ viết khi mô hình đạt**.
- **F20.5** Một lệnh `ai-scanner backtest ml` làm cả ba bước: xuất đặc trưng, huấn luyện trong `.venv-research`, chấm điểm.

### 5.5 F21: Kiểm nghiệm tự động (S27)

- **F21.1** Lịch mới: thứ Bảy 11:00, sau lần tải báo cáo tài chính. Công cụ in tác vụ, chủ dự án tự đăng ký như các lịch khác.
- **F21.2** Trạng thái phương pháp, tính trên 126 phiên gần nhất đã có kết quả:

| Trạng thái | Điều kiện |
|---|---|
| `ĐẠT` | Vượt trội sau chi phí > 0 và cận dưới 95% > 0 |
| `CHƯA ĐỦ BẰNG CHỨNG` | Không thuộc hai loại kia |
| `SUY GIẢM` | Cận trên 95% < 0, hoặc sụt giảm vượt 1,5 lần mức tệ nhất ở vùng phát triển |

- **F21.3** `SUY GIẢM`: dải đỏ trên Bảng quyết định và một dòng trong bản tin. Công cụ **không** tự đổi tham số hay phương pháp.
- **F21.4** So kết quả kế hoạch thật (`plan_result`) với backtest cùng kỳ. Lệch lớn nghĩa là mô phỏng sai: dưới 90% trùng trạng thái khớp, hoặc lệch lợi nhuận trung bình trên 1 điểm phần trăm.
- **F21.5** *Thêm khi làm S27:* dưới 40 phiên có mua trong 126 phiên thì không kết luận theo khoảng tin cậy; bản tin luôn có một dòng trạng thái kèm ngày dữ liệu, để việc backtest ngừng chạy không bị im lặng. Mỗi thứ Bảy tải lại báo cáo tài chính cho tối đa 100 mã, lần lượt hết các mã đủ điều kiện, vì loại trừ và điểm dùng số này.

## 6. Thiết kế kỹ thuật

### 6.1 Luồng thay đổi

```text
Hằng ngày 15:40
  refresh (chỉ số, theo dõi, + MÃ THANH KHOẢN)                      [đổi: F17.1]
   → snapshot: đặc trưng → đủ điều kiện → LOẠI TRỪ → ĐIỂM → chọn    [đổi: F18]
   → CỔNG THỊ TRƯỜNG → kế hoạch → bản tin, cảnh báo, sao lưu        [đổi: E2]

Thứ Bảy
  09:00 báo cáo tài chính → 11:00 BACKTEST → trạng thái phương pháp  [mới: F21]
```

### 6.2 Tệp thay đổi

| Tệp | Loại | Thay đổi | Lát |
|---|---|---|---|
| `analysis/factors.py` | Mới | Loại trừ, điểm ba nhóm, `METHOD = "MF-v1"`. Hàm thuần, không đọc cơ sở dữ liệu | S23 |
| `backtest/engine.py` | Mới | Vòng lặp theo phiên, khớp lệnh, danh mục gối đầu | S24 |
| `backtest/stats.py` | Mới | Newey-West, khoảng tin cậy, sụt giảm, chia vùng | S24 |
| `backtest/report.py` | Mới | Báo cáo chữ và dữ liệu cho màn hình | S25 |
| `scripts/research/train.py`, `backtest/ml.py` | Mới | Học máy: huấn luyện trong `.venv-research`, chấm điểm bằng backtest. Không có đường dự báo hằng ngày vì mô hình không đạt | S28 |
| `analysis/features.py` | Sửa | Thêm `ret_120_20`; bỏ `PERCENTILE_MIN` trùng (G5) | S21, S23 |
| `analysis/fundamentals.py` | Sửa | Điểm F 7 tín hiệu; lọc báo cáo theo ngày đã biết | S23 |
| `analysis/snapshot.py` | Sửa | Gọi `factors`; đọc tiêu chí theo mã thay vì `crit[:2]` | S26 |
| `analysis/commentary.py`, `watchlist.py` | Sửa | C2 mới, C8, câu nhận xét cho lý do loại | S26 |
| `plans/entry.py`, `plans/build.py` | Sửa | Xếp theo điểm mới, cổng thị trường, phiên bản phương pháp | S26 |
| `plans/results.py` | Sửa | Tách phần khớp lệnh để backtest dùng chung | S24 |
| `ingest/refresh.py`, `ingest/fundamentals.py` | Sửa | Phạm vi mã thanh khoản, `--liquid` | S21, S22 |
| `scripts/fundamentals/fetch.py`, `schema.sql` | Sửa | Bảng sự kiện doanh nghiệp | S22 |
| `alerts/run.py`, `digest.py`, `dispatch.py` | Sửa | `config_hash`, dòng phương pháp, giờ kiểm tra phiên | S21, S26 |
| `storage/schema.py` | Sửa | Phiên bản 9: `backtest_run`, chỉ ghi thêm | S24 |
| `cli.py`, `scheduling.py`, `config.py` | Sửa | Lệnh `backtest`, lịch thứ Bảy, giới hạn kế hoạch theo thị trường | S21–S27 |
| `ui/app.py`, `board.py`, `views.py` | Sửa | Cột điểm, trang Kiểm nghiệm, dải cảnh báo | S26, S27 |
| `docs/adr/ADR-013` | Mới | Thay mục 1 của ADR-007 và mục 1 của ADR-008; ghi lý do cổng thị trường khác khuyến nghị R06 | S26 |

`entry_plan.baseline` đã có sẵn để ghi phiên bản, nên không cần đổi bảng kế hoạch.

### 6.3 Chống nhìn trước tương lai

1. Hàm lọc chỉ nhận dữ liệu đã cắt tới t; không nhận kết nối cơ sở dữ liệu.
2. Báo cáo tài chính lọc theo ngày đã biết (F17.6).
3. E/P không cần giá gốc (nguồn cũng để trống EPS quý). Đã kiểm trên 118 cặp năm của 25 mã: vốn hóa suy ra trước một năm lệch trung vị 0,7%, 80% trường hợp lệch dưới 5%; chỉ lệch nhiều khi công ty phát hành lớn trong năm, và tự chỉnh lại mỗi cuối năm. Bảng sự kiện giữ lại để đối chiếu.
   Mã chưa có vốn hóa cuối năm (mới niêm yết) thì bỏ F1 và có cờ `FIN_PARTIAL`.
4. Thống kê phân ngành hiện tại được áp cho quá khứ. Đây là **sai lệch đã biết**, ghi trong báo cáo.
5. Thanh khoản quá khứ tính bằng giá điều chỉnh nên bị thấp hơn thực tế; không so trực tiếp 2020–2022 với 2023 trở đi.

### 6.4 Tiêu chí để `MF-v1` thay RS20 (chốt trước khi xem kết quả)

Trên vùng phát triển, HOSE, trượt giá 25 điểm cơ bản:

1. Vượt trội trung bình sau chi phí so với nhóm đủ điều kiện **lớn hơn 0**.
2. Vượt trội **không thấp hơn** RS20.
3. Dương ở **ít nhất 4 trên 6** đoạn thời gian.
4. Mức sụt giảm lớn nhất **không tệ hơn** RS20.
5. Kiểm thử nhìn trước tương lai đạt 100%.

**Siết thêm ngày 28/12/2026, trước khi có kết quả** (từ rà soát độc lập): cổng thị trường cho MF-v1 đứng ngoài những phiên yếu mà RS20 vẫn mua, chỉ riêng điều đó đã có thể làm nó trông tốt hơn. Vì vậy bản `mf-no-gate` cũng phải đạt cả bốn tiêu chí 1–4 so với RS20. Báo cáo in thêm chênh lệch trên những phiên cả hai cùng mua. Backtest không chạy nếu dưới 80% số mã có báo cáo tài chính.

Đạt cả năm nghĩa là "đủ để thay", **không** có nghĩa là "đã chứng minh sinh lời". Nhãn `EXPERIMENTAL` chỉ xem xét gỡ khi vùng "mới" có ít nhất 126 phiên đạt trạng thái `ĐẠT`.

Với học máy, thêm điều kiện: chênh lệch tương quan hạng so với `MF-v1` có cận dưới 95% lớn hơn 0.

## 7. Tiêu chí nghiệm thu

| # | Cho / Khi / Thì |
|---|---|
| A-F17-a | Lần chạy 15:40 có phiên TCBS hợp lệ, thì ít nhất 80% mã thanh khoản có giá mới |
| A-F17-b | Báo cáo quý 3 kết thúc 30/09, khi lọc cho ngày 15/11, thì không được dùng; ngày 30/11 thì được dùng |
| A-F18-a | Mã lỗ 4 quý, khi điểm đứng đầu, thì không thành ứng viên và hiện `X1_LOSS` |
| A-F18-b | Mã không có báo cáo tài chính, thì vẫn có điểm, kèm cờ `FIN_UNKNOWN` |
| A-F18-c | Thị trường `WEAKER`, thì không lưu kế hoạch nào, và nhóm Ứng viên vẫn hiện mã |
| A-F18-d | Chạy hai lần cùng phiên, thì không sinh kế hoạch hay cảnh báo mới |
| A-F19-a | Cắt dữ liệu ở ngày t rồi lọc, thì kết quả giống hệt khi có đủ dữ liệu, trên 20 ngày ngẫu nhiên |
| A-F19-b | Kết quả backtest cho phiên 25/12/2026, thì trùng ứng viên của lần chạy thật cùng phiên bản |
| A-F19-c | Giá mở cửa ở mức trần, thì lệnh mua không khớp |
| A-F19-d | Dữ liệu ngẫu nhiên không có tín hiệu, thì vượt trội trước chi phí không khác 0 |
| A-F19-e | Dữ liệu giả có tín hiệu cài sẵn, thì backtest tìm ra tín hiệu đó |
| A-F20-a | Tập huấn luyện có nhãn chồng lên tập kiểm tra, thì chương trình dừng với lỗi |
| A-F20-b | Xóa tệp mô hình, thì lần chạy dùng `MF-v1` và bản tin ghi rõ |
| A-F21-a | Phương pháp chuyển sang `SUY GIẢM`, thì có dải đỏ và tham số không đổi |
| A-CHUNG | Mọi kiểm thử cũ vẫn đạt, kể cả khi máy có biến `AIS_*` |

Kiểm thử mới: `test_factors.py`, `test_backtest.py`, `test_events.py`, `test_ml.py`. Cập nhật: `test_snapshot`, `test_plans`, `test_scan`, `test_watchlist`, `test_commentary`, `test_board`, `test_ingest`, `test_fundamentals`, `test_results`.

## 8. Thứ tự

| Lát | Nội dung | Phụ thuộc | Xong khi |
|---|---|---|---|
| **S21** | Sửa nền: G1, G5, G6, G7 | Không | A-F17-a; kiểm thử sạch |
| **S22** | Tải báo cáo tài chính và sự kiện doanh nghiệp | E5 | Đủ khoảng 403 mã, hoặc có danh sách mã không có dữ liệu |
| **S23** | `factors.py`, điểm F, ngày đã biết. Chưa nối vào chạy thật | S21 | A-F17-b, A-F18-a, b |
| **S24** | Lõi backtest, kiểm bằng dữ liệu giả | S23 | A-F19-a, c, d, e |
| **S25** | Chạy backtest thật và phép bỏ từng nhóm; báo cáo | S22, S24 | Có kết luận theo §6.4. **Điểm dừng để chủ dự án xem** |
| **S26** | Đổi thẳng sang `MF-v1`, ADR-013, màn hình, hướng dẫn | S25 | A-F18-c, d; A-F19-b |
| **S27** | Lịch thứ Bảy, trạng thái phương pháp | S26 | A-F21-a |
| **S28** | Học máy | S25, E7 | Có kết luận theo §6.4 |
| **S29** | Dọn code (§9) | S26 | Kiểm thử đạt |

S22 chạy nền trong khi làm S23 và S24. Nếu S22 chậm, S25 vẫn chạy được với nhóm kỹ thuật và ngành.

## 9. Rà soát code: phần thừa và khó bảo trì

Kết quả quét toàn bộ `src/` và `scripts/` ngày 2026-12-28. Nhìn chung code gọn, ít phần chết.

| Phần | Phát hiện | Đề xuất |
|---|---|---|
| `alerts/dispatch.py:18` | Nhập `CHANNELS` nhưng không dùng | Xóa ở S29 |
| `analysis/features.py`, `config.py` | Hai ngưỡng phân vị (G5) | Gộp một nơi ở S21 |
| `analysis/snapshot.py` | Lấy C1, C2 theo vị trí `crit[:2]`; thêm tiêu chí là hỏng | Đọc theo mã ở S26 |
| `scripts/scan/rs20_scan.py`, `buy scan`, `read_scan_csv` | `run` đã tự xếp hạng; đường CSV chép lại quy tắc giá | Sau S26 đường này sinh kế hoạch theo quy tắc cũ. **Đề nghị bỏ ở S29**, chuyển các ca kiểm thử giá trần, giá sàn sang `market/rules.py` |
| `scripts/scan/qlib_pipeline.py`, `notebooks/` | Chỉ notebook dùng | Chuyển `purged_folds`, `newey_west`, `centered_midrank` sang mã mới; giữ notebook làm hồ sơ nghiên cứu |
| `ui/views.py` dòng 142, 223 | Vẫn hướng dẫn chạy scan bằng tay | Sửa chữ ở S26 |
| `docs/USER_MANUAL.md` | Còn ghi tải giá bị chặn, giá mới nhất 05/11 | Cập nhật ở S26 |
| Bảng `fin_obs` | Rỗng, không nơi nào dùng | **Giữ.** Xóa bảng cần thêm bước nâng cấp mà không có lợi ích |
| Bảng `forecast`, `model_registry` | Rỗng | Giữ, S28 dùng |
| `data/intraday_1m.sqlite` (1,68 GB) | Chỉ bộ tải dùng | Giữ; có thể cần cho SPEC v5. Chủ dự án quyết định |
| `sizing/engine.py::size_position` (235 dòng) | Dài, nhưng là thuật toán tham chiếu R10 đã kiểm thử | Không động vào |
| `cli.py::build_parser`, `alerts/run.py::run_scan` | Dài, chạy đúng | Không viết lại; chỉ tách phần mới |

## 10. Rủi ro

| Rủi ro | Xử lý |
|---|---|
| Bộ lọc mới cũng không có lợi thế | Khả năng này có thật. §6.4 và E1 quy định cách xử lý; backtest vẫn có giá trị vì cho biết sự thật |
| Khớp quá khứ | Tham số cố định, đếm số lần thử, tối đa 12 cấu hình, vùng "mới" riêng |
| Số tài chính quá khứ là số đã sửa lại | Báo cáo có và không có nhóm tài chính (F19.9) |
| Mã hủy niêm yết có thể thiếu báo cáo | Đếm và báo; không tự loại khỏi mẫu |
| Dựng lại giá gốc sai | Thử 5 mã, đối chiếu bước giá trước khi tải hàng loạt |
| Lần chạy dài hơn 30 phút, máy ngủ giữa chừng | Bộ tải chạy tiếp được; bản tin báo dữ liệu thiếu |
| Điều khoản dữ liệu FHSC, TCBS | Chỉ dùng trên máy này; báo cáo backtest không gửi ra ngoài |

## 11. Giả định đã dùng

*Thêm khi làm S23, S24 (trước khi xem bất kỳ kết quả lợi nhuận nào):*

- Trạng thái thị trường `UNKNOWN` thì không lập kế hoạch mới, như `WEAKER`.
- Quý mới nhất đã công khai mà kết thúc quá 290 ngày thì coi như không có báo cáo.
- Dưới 5 công ty tài chính có ROE trong phiên thì không chấm F2 cho nhóm này.
- Mã đã hủy niêm yết không có sàn cũ: coi là HOSE cho tới khi có 3 phiên biến động vượt biên độ HOSE hoặc HNX.
- "Vượt trội" = lợi nhuận **sau chi phí** của các kế hoạch khớp trừ lợi nhuận **trước chi phí** trung bình của mọi mã đủ điều kiện cùng sàn. Cách này khắt khe với bộ lọc.
- Phiên có khối lượng 0 (nguồn lặp lại giá cũ khi mã bị đình chỉ) không phải là giao dịch: không mua, không bán được.
- Tới ngày bán mà lần giao dịch cuối cùng đã cách từ 20 phiên thì coi là hủy niêm yết (bán ở 50% giá cuối), kể cả khi mã bị khóa sàn cho tới lúc biến mất.

1. Thời gian giữ 10 phiên và mức cắt lỗ hiện tại giữ nguyên; v6 chỉ đổi cách **chọn** mã.
2. Tối đa 5 kế hoạch mỗi phiên như hiện nay.
3. Ngưỡng thanh khoản 10 tỷ đồng giữ nguyên.
4. Nhóm ngành dùng ICB cấp 2 có sẵn. Hiện chỉ khoảng 10 ngành có từ 5 mã đủ thanh khoản.
5. SPEC v5 (cảnh báo trong phiên) độc lập, không bị v6 chặn.

## 12. Kết quả triển khai (29/12/2026)

| Lát | Kết quả |
|---|---|
| S25 | Backtest số 1, 388/398 mã có báo cáo thu nhập, không có nhìn trước tương lai trên 20 phiên thật, số liệu chính được tính lại độc lập từ giá gốc. `MF-v1` trượt cả bốn tiêu chí §6.4. Theo E1 giữ RS20 và thêm loại trừ; theo E2 cổng thị trường chỉ cảnh báo |
| S26 | `METHOD = "RS20-X1"`. Bỏ phần hiển thị điểm ba nhóm vì không còn dùng để chọn mã. Cảnh báo thị trường yếu ở bản tin, Bảng quyết định, từng kế hoạch và tin nhắn điện thoại |
| S27 | Trạng thái đầu tiên của `RS20-X1`: `SUY GIẢM`. Rà soát nhóm: cảnh báo được đưa lên ngay trên danh sách kế hoạch và vào tin nhắn điện thoại |
| S28 | Backtest số 2: mô hình không đạt F20.4. Không viết đường dự báo hằng ngày, không ghi `model_registry` |
| S29 | Dọn theo §9 (dưới đây), toàn bộ kiểm thử đạt |
| Sau S29 | Chủ dự án bỏ 5 điều kiện loại trừ: `METHOD = "RS20-SMA20"`, bỏ C8, rủi ro chỉ còn là ghi chú (ADR-014). Backtest số 4: vẫn `SUY GIẢM` |

**§9 đã làm:** xóa nhập thừa ở `dispatch.py`; gộp ngưỡng phân vị; đọc tiêu chí theo mã; bỏ `buy scan`, `read_scan_csv` và `sizing.min_percentile`; sửa hướng dẫn. **Giữ lại có lý do:** `scripts/scan/rs20_scan.py` (notebook gọi, và là mốc đối chiếu trong kiểm thử); bản riêng của `purged_folds`, `newey_west` trong mã nghiên cứu (môi trường Python khác); các bảng rỗng `fin_obs`, `forecast`, `model_registry` (xóa cần nâng cấp cơ sở dữ liệu mà không có lợi); `intraday_1m.sqlite` (chủ dự án quyết định).

**Khác với bản đặc tả:** không có tùy chọn `backtest run --method` (chạy thường đã gồm các cách chọn chính). §5.2 mô tả `MF-v1` như đã thử; phần áp dụng hằng ngày là lớp 1, lớp 2 và điều kiện RS20.
