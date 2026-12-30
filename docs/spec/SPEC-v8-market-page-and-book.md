# SPEC v8: Trang Thị trường kiểu bảng tổng quan, "Sổ của tôi" dễ dùng hơn (S37–S39)

- **Trạng thái:** làm xong ngày 29/12/2026 theo yêu cầu của chủ dự án.
- **Yêu cầu:** tab Thị trường giống `invest.fhsc.com.vn`, vẫn giữ nội dung theo ngành đang có; xem lại sáu trang trong "Sổ của tôi" cho thân thiện và hiện đại; sau đó rà mã thừa.
- **Bản chất không đổi:** công cụ phân tích cuối ngày trên máy của chủ tài khoản. Không đặt lệnh, không khuyến nghị. Trang Thị trường chỉ để quan sát: không đổi xếp hạng, 7 tiêu chí hay kế hoạch mua.
- **Người đọc:** chủ dự án (§1, §2); người hoặc agent lập trình (§3 đến §5).

## 1. Trang mẫu có gì, phần mềm làm gì

| Phần trên trang mẫu | Phần mềm | Ghi chú |
|---|---|---|
| Chỉ số có biểu đồ, chọn theo tab | Có | VN-Index, VN30, HNX, UPCOM; 60 phiên cuối ngày thay cho đường trong phiên |
| Độ rộng: trần, tăng, đứng, giảm, sàn và biểu đồ | Có | Theo phiên, 30 phiên; chỉ trên các mã đã tải giá, trang ghi rõ số mã |
| Bản đồ nhiệt theo ngành | Có | Diện tích theo giá trị hoặc khối lượng giao dịch, ngành ICB cấp 2 |
| Khối ngoại | Có | Mua, bán, ròng và 10 phiên gần nhất, trên các mã của VN-Index |
| Thanh khoản so với trung bình | Có | Khối lượng VN-Index 20 phiên, đường trung bình 5 phiên trước đó |
| Góc nhìn cổ phiếu, danh mục theo dõi | Có | Tăng mạnh, giảm mạnh, giá trị giao dịch; danh sách theo dõi của bạn |
| Toàn cảnh: chỉ số châu Á, Mỹ, hàng hóa | Có | 11 mục, kèm ngày của từng số |
| Theo ngành | Giữ nguyên | Bảng 17 ngành và thanh RS20 trung vị vốn có |
| Mã kéo, đẩy chỉ số | Không | Cần số cổ phiếu niêm yết và tỷ lệ tự do chuyển nhượng của mọi mã; chưa có đủ |
| Tự doanh, thỏa thuận, diễn biến trong phiên | Không | Nguồn đang dùng không cho, hoặc cần giá trong phiên |
| Tiền số, quỹ, trái phiếu, vĩ mô, tin tức | Không | Ngoài việc chọn cổ phiếu; tin tức chủ dự án đã bỏ ở SPEC v7 |

Chỉ học bố cục và ý tưởng. Không dùng tên, logo, hình hay lời văn của trang mẫu.

## 2. Giả định đã dùng

1. "Giữ nội dung theo ngành" là giữ cả bảng "Theo ngành" lẫn thanh "RS20 trung vị".
2. Màu theo quy ước Việt Nam: tăng xanh, giảm đỏ, đứng vàng, trần tím, sàn xanh lơ, luôn đi kèm chữ hoặc dấu.
3. Sáu trang của "Sổ của tôi" vẫn không dùng script, như trước.
4. Trang vẫn mở được khi thiếu số thế giới, thiếu cơ sở dữ liệu giá, hoặc ảnh chụp làm trước v8: phần thiếu thì ẩn hoặc hiện "—".

## 3. F28: Trang Thị trường (S37, S38)

- **F28.1** Ba cột: chỉ số, độ rộng, RS20 ngành | bản đồ nhiệt, khối ngoại | thanh khoản, góc nhìn cổ phiếu, mã đang theo dõi. Bên dưới: bảng ngành và toàn cảnh. Dưới 1.200 px còn hai cột, dưới 800 px còn một cột.
- **F28.2** Biểu đồ vẽ ở máy chủ (`ui/draw.py`): SVG và HTML thuần, không thư viện. Rê chuột hiện số của từng điểm.
- **F28.3** Biểu đồ đọc giá trong `market_daily.sqlite` tới phiên của ảnh chụp, không đọc phiên sau đó (`snapshot.market_history`).
- **F28.4** `scripts/context/fetch.py` đọc 11 mục thế giới và 10 phiên khối ngoại. Phiên châu Á của hôm nay chỉ tính sau 16:00 giờ Việt Nam. Một mục lỗi không làm mất mục khác.
- **F28.5** Nguồn chưa có giá mới của một chỉ số thì trang ghi ngày của con số đang hiện.

## 4. F29: "Sổ của tôi" (S39)

- **F29.1** Thanh sáu trang ở đầu mỗi trang; thanh thị trường trên cùng giống các trang khác.
- **F29.2** Mỗi trang mở đầu bằng vài con số trả lời "có gì cần làm không?", rồi tới chi tiết, rồi tới biểu mẫu.
- **F29.3** Vị thế: cần xem, giá trị, lãi lỗ tạm tính. Kế hoạch mua: gom theo phiên vào, thêm khoảng cách từ giá vào tới cắt lỗ. Kiểm nghiệm: bảng có thanh khoảng 95% thay cho khối chữ. Hộp thư: câu tiếng Việt, bản ghi gốc gập lại. Nhật ký: danh sách theo dõi dạng thẻ. Hệ thống: tình trạng từng phần bằng một từ.
- **F29.4** Không đổi biểu mẫu, quy tắc kiểm tra hay cách ghi dữ liệu.

## 5. Nghiệm thu (`tests/test_market_page.py`, `tests/test_context_fetch.py`, `tests/test_ui.py`)

| Mã | Điều kiện |
|---|---|
| A-F28-a | Diện tích ô tỉ lệ với giá trị, không chồng nhau, không ra ngoài khung; mỗi mã có giá là một ô |
| A-F28-b | Chữ trắng trên năm màu ô đạt tương phản 4,5:1; năm nhóm cộng lại bằng số mã đã tải giá |
| A-F28-c | Lịch sử đếm cùng một tập mã; phiên cuối khớp với độ rộng của ảnh chụp; không có phiên sau ảnh chụp |
| A-F28-d | Không có cơ sở dữ liệu giá thì các con số vẫn hiện |
| A-F28-e | Chỉ số có giá cũ thì ghi ngày |
| A-F29-a | Mỗi trang có đủ sáu liên kết và không có script |
| A-F29-b | Kế hoạch mua nói phiên vào, số mã đang chờ, khoảng cách tới cắt lỗ |
| A-F29-c | Hộp thư nói tiếng Việt và giữ bản ghi gốc |
| A-F29-d | Khoảng 95% vừa được vẽ vừa được viết bằng số; màu theo việc khoảng đó có chứa số 0 hay không |

## 6. Mã đã dọn

- `views.py` tách thành phần dùng chung (`views.py`) và sáu trang (`book.py`).
- Bỏ: chuỗi giá nhỏ trong ảnh chụp (biểu đồ nay đọc giá gốc), `SPARK_SESSIONS`, `commentary.CODES`, `fundamentals.SECTOR_NA` (chỉ bài kiểm thử dùng), tham số không dùng của `digest.operational_events`.
- Giữ `/api/board` và `/api/stock`: không trang nào gọi, nhưng nhiều bài kiểm thử dùng chúng để đọc dữ liệu.
