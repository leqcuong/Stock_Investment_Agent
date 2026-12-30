# Hướng dẫn nhận cảnh báo qua Telegram và Zalo

Sau mỗi lần phân tích cuối ngày, công cụ gửi tối đa một tin tới mỗi kênh đang bật, kể cả ngày không có gì. **Tối nào không thấy tin là hệ thống chưa chạy hoặc chưa gửi được.**

Đây là cảnh báo cuối ngày, không phải cảnh báo giá trong phiên.

Chạy mọi lệnh trong PowerShell, từ thư mục dự án:

```powershell
cd d:\AI\VN_Stock_Scanner
```

## 1. Bật Telegram

1. Trong Telegram, tìm **@BotFather**, gửi `/newbot` rồi đặt tên. BotFather trả về một token.
2. Chạy lệnh dưới, dán token rồi nhấn Enter (màn hình không hiện gì khi dán):

   ```powershell
   .\.venv\Scripts\ai-scanner.exe alerts setup telegram
   ```

3. Mở đường dẫn hiện ra, bấm **Start**, rồi nhắn cho bot đúng mã 8 ký tự đang hiện trên máy. Mã có hạn 10 phút.

## 2. Bật Zalo

1. Trong Zalo, tìm Official Account **Zalo Bot Manager**, chọn **Tạo bot**. Token được gửi cho bạn qua tin nhắn Zalo.
2. Chạy lệnh và dán token:

   ```powershell
   .\.venv\Scripts\ai-scanner.exe alerts setup zalo
   ```

3. Mở cuộc trò chuyện với bot vừa tạo và nhắn đúng mã đang hiện trên máy.

Zalo có hạn mức tin nhắn mỗi tháng, con số chính thức chưa xác minh được. Khi hết hạn mức, công cụ chờ tới đầu tháng sau.

## 3. Gửi thử

```powershell
.\.venv\Scripts\ai-scanner.exe alerts test
.\.venv\Scripts\ai-scanner.exe alerts status
```

Tin thử không chứa dữ liệu. Tin thật đầu tiên đến sau lần phân tích kế tiếp có dữ liệu mới; các cảnh báo cũ không được gửi lại.

## 4. Cho chạy tự động

Tạo ba tác vụ Windows, mỗi tác vụ chỉ cần đăng ký một lần:

```powershell
$ais = ".\.venv\Scripts\ai-scanner.exe"
& $ais schedule xml --out temp_file\daily.xml
& $ais schedule xml --task remind --out temp_file\remind.xml
& $ais schedule xml --task send --out temp_file\send.xml
schtasks /Create /TN "AI Stock Scanner daily run" /XML temp_file\daily.xml
schtasks /Create /TN "AI Stock Scanner session reminder" /XML temp_file\remind.xml
schtasks /Create /TN "AI Stock Scanner alert resend" /XML temp_file\send.xml
```

| Tác vụ | Giờ | Việc làm |
|---|---|---|
| daily run | 15:40, khi đăng nhập, khi máy thức dậy | Lấy giá, phân tích, sao lưu, gửi tin |
| session reminder | 15:00 | Nhắc mở phiên TCBS, **chỉ khi** phiên đã hết hoặc hết trước 17:00 |
| alert resend | 16:30 và 20:00 | Gửi lại tin bị lỗi mạng; không có gì chờ thì im lặng |

Máy phải đang bật và bạn đã đăng nhập Windows. Mỗi ngày giao dịch vẫn cần mở phiên TCBS bằng OTP, xem [HUONG_DAN_CAP_NHAT_TOKEN.md](HUONG_DAN_CAP_NHAT_TOKEN.md).

## 5. Đọc tin

| Dòng đầu | Nghĩa là |
|---|---|
| `[CẦN BẠN XỬ LÝ]` | Giá cũ hoặc nguồn giá bị chặn. **Không dùng kết quả của tin này** |
| `[CẦN XEM]` | Có vị thế, thiết lập mua hoặc mã theo dõi cần xem |
| `[KHÔNG CÓ VIỆC]` | Đã phân tích xong với giá mới, không có việc cần xử lý. Ở mức 2, tin vẫn cho biết thị trường, tình trạng bộ lọc, các mã mạnh nhất và từng mã theo dõi đang cách điều kiện bao xa |

Tin chỉ có nội dung khi bạn đã ghi vị thế và danh sách theo dõi vào công cụ.

## 6. Đổi mức chi tiết hoặc tắt

```powershell
.\.venv\Scripts\ai-scanner.exe alerts level telegram --level 0
.\.venv\Scripts\ai-scanner.exe alerts off zalo
```

| Mức | Nội dung |
|---|---|
| 0 | Chỉ số lượng |
| 1 | Thêm mã và trạng thái |
| 2 (đang mặc định) | Thêm giá đóng cửa, mức cắt lỗ, giá vào tối đa |

Không mức nào gửi số lượng cổ phiếu, giá vốn, lãi/lỗ hay tài sản.

**Tín hiệu giá trong tin** (ví dụ "Bật từ đáy", "Vượt EMA20") cho biết chuyện đã xảy ra ở giá đóng cửa. Mỗi dòng có kèm kết quả quá khứ của tín hiệu đó. Tín hiệu không phải kế hoạch mua: chưa tín hiệu nào chứng minh được lợi thế.

**Lưu ý về điều khoản TCBS:** mục 3(c) không cho cung cấp dữ liệu, kể cả đã xử lý, cho bên thứ ba nếu chưa có chấp thuận bằng văn bản. Tin mức 1 và 2 được lưu trên máy chủ Telegram hoặc Zalo. Nếu TCBS trả lời là không được, hãy chuyển về mức 0 hoặc tắt kênh.

## 7. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `AUTH_401`, `AUTH_403`, `AUTH_404` | Token sai, hoặc bạn đã chặn bot. Chạy lại `alerts setup` |
| Kênh "BỊ NGẮT" | Ba lần liên tiếp bị từ chối. Chạy lại `alerts setup` |
| `TRANSIENT_NETWORK` | Mất mạng hoặc kênh bị chặn. Công cụ tự gửi lại; muốn gửi ngay thì chạy `alerts send` |
| `QUOTA_429` | Hết hạn mức tháng của Zalo |
| Tin ghi "có thể trùng" | Lần trước không rõ đã gửi được chưa nên gửi lại |
| Không nhận được mã khi thiết lập | Nhắn trong cuộc trò chuyện riêng với bot, không phải nhóm |

Token được cất trong Windows Credential Manager. Đừng dán token vào chat, file cấu hình hay ảnh chụp. Nếu lộ, thu hồi ở @BotFather hoặc Zalo Bot Manager rồi chạy lại `alerts setup`.
