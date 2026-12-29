# SPEC v4: Gửi cảnh báo ra điện thoại qua Telegram hoặc Zalo (S14–S17)

- **Trạng thái:** Chủ dự án duyệt §3 ngày 2026-12-28. Đã code và qua kiểm thử tự động S14 đến S17. **Chưa** gửi thử với Telegram và Zalo thật, chưa chạy 5 phiên nghiệm thu.
- **Quyết định đã chốt khác với đề xuất ban đầu:** làm cả hai kênh cùng lúc (D1); mức chi tiết mặc định là **2** (D2); D5 tách sang [SPEC v5](SPEC-v5-intraday-alerts.md). Ở chỗ nào phần dưới nói khác, bảng §3 và [ADR-012](../adr/ADR-012-phone-channels.md) là bản đúng.
- **Dựa trên:** [ADR-011](../adr/ADR-011-alert-outbox-and-delivery.md) (outbox và nhật ký gửi), [ADR-005](../adr/ADR-005-packaging-secrets-scheduling.md) (cất khóa, lịch chạy), [R11](../../research/findings/R11_findings.md) (nghiên cứu kênh), handoff A22 và A27.
- **Bản chất:** công cụ phân tích cho chính chủ tài khoản. Tin nhắn chỉ báo "có việc cần xem", không đặt lệnh, không khuyến nghị mua, bán hay giữ.
- **Người đọc:** chủ dự án (đọc §1 đến §3); người hoặc agent lập trình (đọc §4 đến §9).

## 1. Kết luận của nhóm

1. **Làm Telegram trước, Zalo sau**, trên cùng một khung gửi tin. Thêm Zalo về sau chỉ là thêm một bộ chuyển.
2. **Mặc định tin nhắn không chứa mã, giá hay trạng thái từng mã**, chỉ có số lượng việc cần xem. Lý do là điều khoản TCBS (§2.1). Muốn chi tiết hơn thì cần quyết định D2.
3. **Mỗi lần phân tích có tối đa một tin**, kể cả ngày không có gì. Nhờ vậy, tối nào không thấy tin là biết hệ thống chưa chạy.
4. **Phải sửa phần nền trước (S14).** Hiện chưa có gì tự chạy và một số lỗi khiến cảnh báo bị bỏ sót (§2.3). Nối Telegram ngay thì điện thoại vẫn im lặng.
5. **Đây là cảnh báo cuối ngày, không phải cảnh báo giá trong phiên.** Hệ thống chỉ có giá đóng cửa.

## 2. Căn cứ

### 2.1 Điều khoản TCBS là ràng buộc lớn nhất

Điều khoản iFlash Open API, mục 3(c), viết rằng khách hàng:

> "không được cung cấp cho bên thứ ba nào khác một phần hay toàn bộ các thông tin (bao gồm thông tin nguyên bản nhận được từ API và thông tin đã được xử lý từ thông tin nguyên bản đó). Trường hợp cần phải cung cấp, Khách hàng phải thông báo tới TCBS và nhận được chấp thuận bằng văn bản của TCBS."

Tin nhắn bot được lưu trên máy chủ của Telegram hoặc Zalo. Điều khoản không nói rõ việc tự gửi cho chính mình qua ứng dụng nhắn tin có bị coi là cung cấp cho bên thứ ba hay không. Trạng thái "FPT thủng cắt lỗ" được tính từ giá TCBS nên có thể bị coi là "thông tin đã được xử lý". Nhóm chọn cách hiểu thận trọng; đây không phải ý kiến pháp lý.

### 2.2 So sánh kênh (kiểm tra ngày 2026-12-28)

| | Telegram | Zalo Bot |
|---|---|---|
| Kết nối từ máy này | Được (0,8 giây) | Được (0,3 giây) |
| Chi phí | Miễn phí | Có bản miễn phí. Hạn mức chính thức **chưa xác minh được** vì trang giá báo lỗi 500; một bài của bên thứ ba ghi khoảng 3.000 tin/tháng |
| Độ dài tin | 4.096 ký tự | 2.000 ký tự |
| Giới hạn tốc độ | Khoảng 1 tin/giây mỗi cuộc trò chuyện | Không công bố; lỗi 429 nghĩa là hết hạn mức tháng |
| Lấy `chat_id` | `getUpdates`, có tài liệu rõ | `getUpdates`, nhưng Zalo ghi chỉ nên dùng khi phát triển, thử nghiệm |
| Chống gửi trùng | Không có | Không có trong tài liệu |
| Điều khoản đáng lưu ý | Cấm spam; không thấy hạn chế nội dung tài chính cá nhân | §VIII.2 cấm "sử dụng Output để ra quyết định trong lĩnh vực tài chính… mà không có chuyên môn hợp pháp" |
| Rủi ro tại Việt Nam | Có lệnh chặn tháng 5/2025. Số đo của OONI cho thấy đã gỡ từ tháng 7/2025. Chưa thấy văn bản chính thức hủy lệnh, nên có thể bị chặn lại | Thấp |

**Chọn Telegram trước** vì tài liệu đầy đủ, miễn phí rõ ràng và điều khoản ít vướng hơn. Zalo là phương án dự phòng nếu Telegram bị chặn. Trước khi làm S17 phải biết hạn mức chính thức và chủ dự án chấp nhận điều khoản §VIII.2.

### 2.3 Hiện trạng: cái đã có và cái còn thiếu

**Đã có:** sự kiện chỉ ghi thêm, không gửi trùng khi chạy lại; nhật ký gửi theo từng kênh; giãn cách thử lại 5 phút, 30 phút, 2 giờ, 6 giờ; HIGH được xếp trước; dữ liệu giả lập bị chặn khỏi kênh ngoài.

**Còn thiếu:**

| # | Vấn đề | Hậu quả nếu bỏ qua |
|---|---|---|
| G1 | Lịch chạy 15:40 **chưa đăng ký** trong Windows | Không có gì tự chạy, không có tin |
| G2 | Chưa có giao dịch và mã theo dõi nào được ghi (đều bằng 0) | Không có vị thế để cảnh báo cắt lỗ hay chốt lời |
| G3 | Phiên TCBS hết hạn làm bộ tải dừng với mã `CRAWL_STOPPED`, trong khi cảnh báo "cần bạn xử lý" chỉ nhận mã bắt đầu bằng `VNSTOCK` | Lỗi hay gặp nhất, quên OTP, lại không tạo cảnh báo |
| G4 | Lần chạy tự động chỉ tải giá của chỉ số, mã theo dõi và mã liên quan. Quét toàn thị trường cần 80% mã thanh khoản có giá mới; tải đủ mất khoảng 4 giờ | Lần chạy tự động thường không tạo được thiết lập mua mới |
| G5 | Kênh mới sẽ nhận **toàn bộ sự kiện cũ**, vì hàm `due()` không có mốc bắt đầu | Bật Telegram là bị dội tin cũ |
| G6 | `deliver_by` có cột nhưng chưa bao giờ được ghi | Thiết lập mua đã quá hạn vẫn được gửi |
| G7 | Kênh nhận JSON thô, chưa có bước soạn tin | Tin không đọc được, lộ toàn bộ chi tiết |
| G8 | Chưa có ngắt kênh sau ba lần lỗi xác thực (ADR-011 mục 5) | Token hỏng vẫn thử lại mãi với từng sự kiện mới |
| G9 | Việc thử lại chỉ xảy ra khi có lần chạy kế tiếp | Mất mạng lúc 15:40 thì có thể tới hôm sau mới gửi |

## 3. Quyết định cần chủ dự án

| # | Câu hỏi | Đề xuất của nhóm | Chủ dự án chốt (2026-12-28) |
|---|---|---|---|
| **D1** | Kênh đầu tiên? | **Telegram.** Zalo làm sau ở S17 | Cả Telegram và Zalo |
| **D2** | Mức chi tiết của tin nhắn (§5.2)? | **Mức 0** (chỉ số lượng). Chỉ lên mức 1 khi TCBS đồng ý bằng văn bản (mẫu thư ở phụ lục), hoặc khi bạn đã đọc mục 3(c) và tự chấp nhận rủi ro | Càng chi tiết càng tốt: **mức 2**. Dùng cá nhân; đang hỏi TCBS |
| **D3** | Gửi tin cả ngày không có việc? | **Có**, để phân biệt "không có gì" với "máy không chạy" | Có |
| **D4** | Nhắc mở phiên TCBS lúc mấy giờ? | **15:00** các ngày giao dịch, chỉ khi phiên không còn hạn tới 16:00 | Chỉ nhắc khi phiên sắp hết hoặc đã hết |
| **D5** | Có cần cảnh báo giá **trong phiên**? | **Chưa.** Cần nguồn dữ liệu thời gian thực, máy bật cả phiên và bộ quy tắc riêng, nên phải có spec khác | Có: SPEC v5 |

## 4. Thảo luận của nhóm

**Người dùng.** "Tôi không ngồi trước máy lúc 15:40. Tôi cần biết tối nay có phải mở máy không. Đừng gửi 10 tin một lúc, tôi sẽ tắt thông báo."

**BA.** Có ba tình huống: có việc cần xem; không có việc; hệ thống cần tôi làm gì đó (OTP, khóa FHSC). Mỗi tình huống phải nhận ra được ngay ở dòng đầu.

**Chuyên gia giao dịch.** Cảnh báo cuối ngày dùng để chuẩn bị cho phiên sau, nên gửi trong buổi chiều hoặc tối là đủ. Tin về thiết lập mua gửi sau 9:00 phiên kế tiếp là vô dụng và nguy hiểm vì dễ mua đuổi. Cảnh báo vị thế thì dù trễ vẫn phải gửi, kèm nhãn TRỄ.

**Chuyên gia tài chính.** Không đưa lãi/lỗ, giá vốn, số lượng hay tổng tài sản vào tin ở bất kỳ mức nào. Báo cáo tài chính FHSC cũng không đưa vào tin, vì điều khoản FHSC cấm truyền tải lại.

**Chuyên gia quản trị rủi ro.** Rủi ro lớn nhất là *im lặng bị hiểu là an toàn*. Vì vậy cần có tin mỗi ngày (D3), và tin phải nói rõ khi giá cũ. Khi giá cũ, "0 vị thế cần xem" không được trình bày như một kết quả tốt.

**Tech leader.** Dùng lại outbox, không viết cơ chế gửi thứ hai. Gửi bằng thư viện chuẩn `urllib`, không thêm thư viện bot. Token nằm trong URL của cả hai API, nên không được ghi URL hay nội dung ngoại lệ vào log.

**Product owner.** Cắt lát sao cho sau S15 đã dùng được. Không làm: nút bấm trong tin, ra lệnh qua chat, nhiều người nhận, nhóm chat, biểu đồ dạng ảnh.

**Phó giám đốc dự án.** S14 là điều kiện bắt buộc của S15. D2 không chặn tiến độ vì mức 0 làm được ngay.

**Bất đồng đã giải quyết:**

| Bất đồng | Kết luận |
|---|---|
| Người dùng muốn thấy mã ngay trong tin; quản trị rủi ro lo điều khoản TCBS | Xây sẵn cả ba mức, mặc định mức 0, tăng mức là hành động chủ động có xác nhận |
| Gửi từng sự kiện hay gộp? | Gộp một tin mỗi lần phân tích. Nhật ký vẫn ghi riêng từng sự kiện |
| Zalo phổ biến hơn, sao không làm trước? | Hạn mức chưa rõ và điều khoản tài chính vướng hơn. Khung gửi chung giúp chuyển kênh sau này ít tốn công |

## 5. Yêu cầu chức năng

### 5.1 F10: Sửa phần nền (S14)

- **F10.1** Bộ tải dừng vì phiên hết hạn phải trả về mã lỗi riêng `VNSTOCK_SOURCE_OTP`, và tạo sự kiện vận hành "cần mở phiên TCBS", tối đa một lần mỗi phiên giao dịch (G3).
- **F10.2** Mỗi kênh ngoài có **mốc kích hoạt**. Chỉ gửi sự kiện tạo sau mốc này. Tắt rồi bật lại kênh sẽ đặt mốc mới (G5).
- **F10.3** Sự kiện `ENTRY_SETUP` được ghi `deliver_by` bằng 09:00 của phiên kế tiếp. Quá hạn thì ghi `EXPIRED_BEFORE_DELIVERY`, vẫn giữ trong hộp thư trên máy (G6).
- **F10.4** Ba lần lỗi xác thực liên tiếp (401, 403) thì ngắt kênh với mã `CHANNEL_AUTH_REQUIRED`, hiện dải đỏ trên web. Thiết lập lại kênh sẽ mở lại (G8).
- **F10.5** Hướng dẫn vận hành có mục đăng ký lịch 15:40. Chủ dự án tự đăng ký, công cụ không tự làm (G1).

### 5.2 F11: Nội dung tin nhắn (S15)

Một hàm thuần soạn tin từ các sự kiện chờ gửi và số đếm của bản tin. Nội dung bằng tiếng Việt, văn bản thường, tối đa 1.000 ký tự.

| Mức | Có gì trong tin | Không bao giờ có |
|---|---|---|
| **0** (mặc định) | Phiên, số việc theo nhóm, độ mới của dữ liệu, việc hệ thống cần làm | Mã, giá, trạng thái từng mã |
| **1** | Mức 0 cộng mã và trạng thái, tối đa 10 mã HIGH và 3 thiết lập mới | Giá, %, mức cắt lỗ |
| **2** | Mức 1 cộng giá đóng cửa và mức cắt lỗ hoặc giá vào tối đa. *Từ 29/12/2026:* thêm VN-Index, độ rộng, mức thua kém của bộ lọc khi `SUY GIẢM`, và với từng mã: % ngày, % 20 phiên, khoảng cách tới SMA20, thứ hạng RS20. Thiết lập đã qua giờ mở cửa vẫn được nêu tên để theo dõi nhưng không kèm giá vào | Số lượng, giá vốn, lãi/lỗ, tài sản, báo cáo tài chính |

Ví dụ mức 0 (số liệu minh họa):

```text
[CẦN XEM] Phiên 28/12
2 vị thế cần xem xét
1 mã theo dõi đổi trạng thái
Dữ liệu: mới. Mở Bảng quyết định trên máy để xem chi tiết.
Chỉ là phân tích, không phải khuyến nghị.
```

```text
[KHÔNG CÓ VIỆC] Phiên 28/12
Đã phân tích xong, không có thay đổi cần xem.
Dữ liệu: mới.
```

```text
[CẦN BẠN XỬ LÝ] Phiên 28/12
Phiên TCBS đã hết hạn, giá đang trễ 1 phiên.
Kết quả hôm nay KHÔNG dùng được. Mở phiên bằng OTP trên máy rồi chạy lại.
```

- Dòng đầu chọn theo thứ tự: cần xử lý, cần xem, không có việc.
- Khi giá cũ, không dùng nhãn `[KHÔNG CÓ VIỆC]`.
- Vị thế đang ở trạng thái cảnh báo từ hôm trước vẫn được **đếm** trong tin mỗi ngày, dù không tạo sự kiện mới.
- Lần chạy trễ thêm chữ `TRỄ` kèm giờ chạy thật.
- Không ghi địa chỉ `127.0.0.1` vào tin, vì điện thoại không mở được.

### 5.3 F12: Gửi tin (S15)

- **F12.1** Sau khi lần phân tích đã lưu xong mới gửi. Lỗi gửi **không bao giờ** làm hỏng lần phân tích hay bản sao lưu.
- **F12.2** Mọi sự kiện chờ gửi được gộp vào một tin. Ghi `started` cho từng sự kiện trước khi gửi, rồi `sent` cùng một mã tin.
- **F12.3** Chạy lại mà không có gì mới thì không gửi. Dữ liệu đổi và có sự kiện mới thì gửi một tin mới, ghi "cập nhật".
- **F12.4** Lỗi mạng tạm thời: thử lại tối đa 2 lần trong 60 giây. Vẫn lỗi thì theo giãn cách của ADR-011. Mã 429 của Telegram dùng `retry_after` nếu có; 429 của Zalo là hết hạn mức nên dừng tới tháng sau.
- **F12.5** Mỗi lần gửi chờ tối đa 10 giây, chỉ dùng HTTPS, có kiểm tra chứng chỉ.
- **F12.6** Lệnh `ai-scanner alerts send` gửi các tin còn chờ mà không phân tích lại (G9). Lịch chạy gọi lệnh này lúc 16:30 và 20:00.
- **F12.7** Nếu máy tắt giữa lúc gửi và lúc ghi nhận, có thể có một tin trùng. Tin gửi lại có chữ "có thể trùng".

### 5.4 F13: Thiết lập kênh và an toàn (S15)

```powershell
.\.venv\Scripts\ai-scanner.exe alerts setup telegram   # nhập token (không hiện khi gõ) và ghép điện thoại
.\.venv\Scripts\ai-scanner.exe alerts test             # gửi một tin thử, không chứa dữ liệu
.\.venv\Scripts\ai-scanner.exe alerts status           # kênh, mốc kích hoạt, lần gửi cuối, lỗi
.\.venv\Scripts\ai-scanner.exe alerts off              # tắt kênh
```

- **F13.1** Ghép điện thoại: công cụ hiện một mã ngẫu nhiên dùng một lần, có hạn 10 phút. Người dùng gửi mã đó cho bot; công cụ chỉ lưu `chat_id` của cuộc trò chuyện riêng gửi đúng mã.
- **F13.2** Token và `chat_id` cất trong Windows Credential Manager. Không ghi vào YAML, SQLite, log, bản sao lưu hay màn hình.
- **F13.3** Kênh chỉ gửi đi. Ngoài lúc ghép, công cụ không đọc tin nhắn đến và không nhận lệnh qua chat.
- **F13.4** Đổi mức bằng `alerts level telegram --level 0|1|2`. Bước gõ xác nhận mục 3(c) đã bỏ, vì chủ dự án đã quyết định ở D2.
- **F13.5** Trang System hiện trạng thái kênh. Bảng quyết định hiện dải đỏ khi kênh bị ngắt hoặc còn tin HIGH chưa gửi được.

### 5.5 F14: Nhắc việc trước giờ chạy (S16)

- **F14.1** Lệnh `ai-scanner alerts remind`, theo lịch lúc 15:00. Nếu là ngày giao dịch và phiên TCBS không còn hạn tới 16:00, gửi một tin "Mở phiên TCBS trước 15:40". Tối đa một tin mỗi ngày.
- **F14.2** Khóa FHSC còn từ 5 ngày trở xuống thì thêm một dòng vào tin hằng ngày.
- **F14.3** Máy tắt thì không nhắc được. Hướng dẫn phải ghi rõ giới hạn này.

### 5.6 F15: Zalo Bot (S17, tùy chọn)

Cùng khung gửi, soạn tin và lệnh thiết lập. Chỉ thêm bộ chuyển Zalo và cách đọc mã lỗi của Zalo. Điều kiện bắt đầu: có hạn mức chính thức, xác nhận bot chủ động nhắn được mỗi ngày, và chủ dự án chấp nhận §VIII.2.

## 6. Thiết kế kỹ thuật

```text
run --auto ─► tải giá ─► phân tích ─► lưu sự kiện + bản tin ─► hộp thư trên máy
                                                         └──► soạn tin (mức 0/1/2) ─► Telegram | Zalo
alerts send   (16:30, 20:00) ─► gửi các tin còn chờ
alerts remind (15:00)        ─► kiểm tra phiên TCBS ─► tin nhắc
```

| Tệp | Thay đổi |
|---|---|
| `alerts/message.py` (mới) | Hàm thuần soạn tin theo mức |
| `alerts/channels.py` (mới) | Bộ chuyển Telegram và Zalo; phân loại lỗi; cất token và `chat_id` qua `keyring` |
| `alerts/dispatch.py` (mới) | Gửi gộp, mốc kích hoạt, ngắt kênh, nhắc phiên |
| `alerts/outbox.py` | Ghi `deliver_by`; cảnh báo vận hành một lần mỗi phiên |
| `ingest/refresh.py` | Mã lỗi riêng cho phiên hết hạn (F10.1) |
| `alerts/run.py`, `cli.py` | Gọi kênh ngoài sau khi lưu; nhóm lệnh `alerts` |
| `scheduling.py` | Hai tác vụ mới: nhắc 15:00, gửi lại 16:30 và 20:00 |
| `storage/schema.py` | Migration kế tiếp: hai bảng chỉ ghi thêm `channel_log` (kênh, bật/tắt/ngắt, mức, thời điểm) và `reminder_log` |
| `pyproject.toml` | Khai báo `keyring` là thư viện trực tiếp (hiện chỉ có mặt nhờ thư viện khác) |
| `ui/views.py`, `ui/board.py` | Trạng thái kênh, dải đỏ |
| `docs/` | USER_MANUAL, THIRD_PARTY, và ADR-012 ghi quyết định D1, D2 |

Theo quy tắc sẵn có của dự án, bản khôi phục từ sao lưu không gửi lại sự kiện cũ ra kênh ngoài.

## 7. Tiêu chí nghiệm thu

Viết kiểm thử trước, chạy với máy chủ giả trên `127.0.0.1`. Kiểm thử tự động không gọi Telegram hay Zalo thật.

| # | Cho / Khi / Thì |
|---|---|
| A-F10-a | Phiên TCBS hết hạn, khi chạy hai lần trong một phiên giao dịch, thì có đúng một sự kiện "cần mở phiên" |
| A-F10-b | Có 50 sự kiện cũ, khi bật Telegram, thì không tin cũ nào được gửi |
| A-F10-c | Thiết lập mua chưa gửi được tới 09:00 phiên sau, thì bị bỏ; cảnh báo vị thế cùng lúc vẫn gửi, có nhãn TRỄ |
| A-F10-d | Ba lần 401 liên tiếp, thì kênh bị ngắt và lần chạy sau không gọi mạng |
| A-F11-a | Mức 0 với dữ liệu có 5 mã, thì tin không chứa mã, giá hay % nào |
| A-F11-b | Mọi mức, thì tin không chứa số lượng, giá vốn, lãi/lỗ hay từ "nên mua", "nên bán" |
| A-F11-c | Giá cũ và không có cảnh báo, thì dòng đầu không phải `[KHÔNG CÓ VIỆC]` |
| A-F11-d | Vị thế ở trạng thái cảnh báo ngày thứ ba, thì vẫn được đếm trong tin |
| A-F12-a | 7 sự kiện trong một lần chạy, thì có 1 tin và 7 dòng `sent` cùng mã tin |
| A-F12-b | Chạy lại không có gì mới, thì không có tin thứ hai |
| A-F12-c | Kênh mất mạng, thì phân tích và sao lưu vẫn hoàn tất; `alerts send` sau đó gửi đúng một tin |
| A-F12-d | Dừng đột ngột giữa lúc gửi và ghi nhận, thì tối đa một tin trùng và có nhãn |
| A-F13-a | Token giả đi qua mọi đường lỗi, thì không xuất hiện trong log, cơ sở dữ liệu, bản sao lưu hay màn hình |
| A-F13-b | Người lạ nhắn cho bot, hoặc gửi mã sai hay quá hạn, thì `chat_id` không được lưu |
| A-F13-c | Dữ liệu giả lập, thì không gửi được ra kênh ngoài |
| A-F14-a | Ngày nghỉ, hoặc phiên TCBS còn hạn, thì không nhắc |

**Nghiệm thu thật:** chủ dự án nhận tin trên điện thoại bằng cả Wi-Fi lẫn mạng di động, sau đó chạy đủ 5 phiên giao dịch liên tiếp. Mỗi phiên phải có đúng một tin tổng kết, hoặc giải thích được vì sao thiếu.

## 8. Thứ tự thực hiện

| Lát | Nội dung | Phụ thuộc | Xong khi |
|---|---|---|---|
| **S14** | Sửa phần nền F10 | Duyệt spec | A-F10-a đến d đạt; toàn bộ kiểm thử cũ vẫn đạt |
| **S15** | Soạn tin, gửi Telegram, thiết lập, web | S14, D1–D3 | A-F11, A-F12, A-F13 đạt; tin thử tới điện thoại |
| **S16** | Nhắc OTP và khóa FHSC | S15, D4 | A-F14-a đạt; chạy thật 5 phiên |
| **S17** | Zalo (tùy chọn) | S15, điều kiện ở §5.6 | Cùng bộ kiểm thử với bộ chuyển Zalo |

**Việc chỉ chủ dự án làm được:**
1. Trả lời D1 đến D5.
2. Tạo bot với @BotFather và giữ token. **Không gửi token vào chat này**; chỉ nhập khi chạy `alerts setup`.
3. Ghi các vị thế đang nắm và danh sách theo dõi vào công cụ (G2). Thiếu bước này, tin hằng ngày gần như trống.
4. Đăng ký lịch chạy trong Windows (G1) và mở phiên TCBS mỗi ngày giao dịch.
5. Nếu muốn mức 1 hoặc 2: hỏi TCBS theo phụ lục.

## 9. Rủi ro còn lại

| Rủi ro | Xử lý |
|---|---|
| Laptop tắt hoặc ngủ lúc 15:40 | Chạy bù khi đăng nhập, tin có nhãn TRỄ. Không có tin nghĩa là chưa chạy |
| Quên OTP | Nhắc 15:00; tin hằng ngày nói rõ kết quả không dùng được |
| Telegram bị chặn lại | Hộp thư trên máy vẫn đủ; web báo đỏ; chuyển sang Zalo (S17) |
| Vi phạm điều khoản TCBS | Mức 0 mặc định; hỏi TCBS trước khi tăng. Mức 0 vẫn có số đếm suy ra từ dữ liệu, nên rủi ro là rất thấp chứ không bằng không |
| Lộ token | Người có token gửi được tin giả dưới tên bot. Thu hồi token ở @BotFather rồi thiết lập lại. Công cụ không nhận lệnh qua chat nên không ảnh hưởng dữ liệu |
| Ít thiết lập mua mới vì G4 | Không thuộc spec này. Cần quyết định riêng về việc tải toàn bộ mã mỗi tối (khoảng 4 giờ) |
| Quy tắc cảnh báo chưa được kiểm chứng | Giữ nhãn EXPERIMENTAL; tin luôn ghi "không phải khuyến nghị" |

## Phụ lục: mẫu câu hỏi gửi TCBS

> Tôi là khách hàng đang sử dụng iFlash Open API cho tài khoản cá nhân. Tôi muốn dùng một bot Telegram hoặc Zalo riêng, chỉ mình tôi nhận tin, để tự nhắc cuối ngày. Nội dung gồm mã chứng khoán, trạng thái do tôi tự tính và có thể có giá đóng cửa. Theo mục 3(c) Điều khoản và Điều kiện iFlash Open API, việc này có được coi là cung cấp thông tin cho bên thứ ba không? Nếu có, đề nghị TCBS xem xét chấp thuận bằng văn bản cho mục đích cá nhân nêu trên.

## Nguồn

- Điều khoản TCBS iFlash Open API: <https://www.tcbs.com.vn/wp-content/uploads/2026/02/iFlash-TNC-Song-ngu.pdf>
- Zalo Bot: [gửi tin](https://bot.zapps.me/docs/apis/sendMessage), [mã lỗi](https://bot.zapps.me/docs/error-code/), [getUpdates](https://bot.zapps.me/docs/apis/getUpdates/), [điều khoản](https://bot.zapps.me/docs/terms) (cập nhật 11/6/2026)
- Hạn mức Zalo, bên thứ ba, chưa xác minh: [SSD Nodes](https://www.ssdnodes.com/learn/lang/vi/zalo-bot-in-n8n-bot-token-oa-or-qr-login)
- Telegram: [Bot API](https://core.telegram.org/bots/api), [FAQ](https://core.telegram.org/bots/faq)
- Tình trạng chặn Telegram: [OONI](https://explorer.ooni.org/findings/382823169800), [vietnamspot.ru](https://vietnamspot.ru/en/blog/vietnam-telegram-block) (nguồn thứ cấp)
