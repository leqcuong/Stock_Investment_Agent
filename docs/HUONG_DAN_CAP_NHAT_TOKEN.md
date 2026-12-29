# Hướng dẫn cập nhật token và khóa API

Công cụ dùng hai nguồn dữ liệu, mỗi nguồn có cách gia hạn riêng:

| Nguồn | Dùng để lấy | Cần cập nhật | Khi nào | Lệnh |
|---|---|---|---|---|
| **TCBS** | Giá cuối ngày | Phiên đăng nhập (token), mở bằng Smart OTP | Mỗi ngày cần lấy giá; phiên dài tối đa 24 giờ | `& "$HOME\.venv\Scripts\vnstock.exe" auth tcbs` |
| **FHSC** | Báo cáo tài chính | Khóa API | 30 ngày một lần | `& "$HOME\.venv\Scripts\vnstock.exe" keys set fhsc` |

Token của bot Telegram và Zalo không hết hạn định kỳ; cách thiết lập ở [HUONG_DAN_CANH_BAO_DIEN_THOAI.md](HUONG_DAN_CANH_BAO_DIEN_THOAI.md).

## Chuẩn bị

Mở PowerShell. Các lệnh bên dưới ghi đủ đường dẫn, sao chép nguyên dòng (kể cả dấu `&` ở đầu) là chạy được trong mọi cửa sổ.

Xem nguồn nào cần cập nhật:

```powershell
& "$HOME\.venv\Scripts\vnstock.exe" keys
```

- `tcbs ... Session needed`: phiên TCBS đã hết, làm mục 1.
- `fhsc ... renew the key by <ngày>`: hạn đổi khóa FHSC, làm mục 2 trước ngày đó.

## 1. TCBS: mở phiên mới (hằng ngày)

1. Mở ứng dụng TCInvest trên điện thoại và lấy mã Smart OTP (iOTP).
2. Chạy lệnh:

   ```powershell
   & "$HOME\.venv\Scripts\vnstock.exe" auth tcbs
   ```

3. Gõ mã OTP rồi nhấn Enter. Màn hình **không hiện gì khi gõ**, đó là bình thường.
4. Chạy lại `& "$HOME\.venv\Scripts\vnstock.exe" keys`. Dòng `tcbs` không còn chữ `Session needed` là được.
5. Lấy giá mới và phân tích, chạy từ thư mục dự án sau khi thị trường đóng cửa:

   ```powershell
   cd d:\AI\VN_Stock_Scanner
   .\.venv\Scripts\ai-scanner.exe run --auto
   ```

Nếu đã đăng ký lịch chạy tự động lúc 15:40, hãy mở phiên **trước 15:40** và bỏ qua bước 5. Token không tự gia hạn: hết phiên thì phải gõ OTP mới.

## 2. FHSC: đổi khóa API (30 ngày một lần)

1. Đăng nhập trang của FHSC, vào **Quản lý API** và tạo khóa mới. Tài liệu của FHSC: <https://developers.fhsc.com.vn/introduction>
2. Sao chép **API Key**. Công cụ **không cần Secret Key** (dùng cho tài khoản và đặt lệnh), đừng nhập hay lưu nó ở đây.
3. Chạy lệnh, dán API Key rồi nhấn Enter (màn hình cũng không hiện gì):

   ```powershell
   & "$HOME\.venv\Scripts\vnstock.exe" keys set fhsc
   ```

4. Kiểm tra khóa có dùng được không:

   ```powershell
   & "$HOME\.venv\Scripts\vnstock.exe" keys check fhsc
   ```

Khóa mới ghi đè khóa cũ. Hạn 30 ngày được **tính từ ngày lưu khóa vào máy**, không phải ngày tạo trên web, nên hãy lưu ngay trong ngày tạo.

Khi khóa hết hạn, các báo cáo tài chính đã tải vẫn còn, chỉ không tải thêm được. Giá và phân tích hằng ngày không bị ảnh hưởng.

## 3. Khi nào cần đổi khóa API của TCBS

Việc hằng ngày ở mục 1 chỉ cần OTP. Chỉ đổi khóa API khi bạn đã tạo khóa mới hoặc hủy khóa cũ bên TCBS:

```powershell
& "$HOME\.venv\Scripts\vnstock.exe" keys set tcbs
& "$HOME\.venv\Scripts\vnstock.exe" auth tcbs
```

## 4. Cảnh báo trên màn hình web

- **Phiên TCBS:** thanh trên cùng của Bảng quyết định ghi giờ hết phiên. Còn dưới 2 giờ thì có nhắc, hết phiên thì có dải đỏ.
- **Khóa FHSC:** trang System ghi số ngày còn lại. Bảng quyết định và bản tin cuối ngày nhắc từ 5 ngày trước hạn.

Vừa cập nhật xong mà web vẫn báo cũ thì đợi khoảng 5 phút rồi tải lại trang, vì web chỉ kiểm tra lại theo chu kỳ.

## 5. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `vnstock` is not recognized, hoặc `The expression after '&' ... not valid` | Sao chép nguyên lệnh đầy đủ trong hướng dẫn này, bắt đầu bằng `& "$HOME\.venv\Scripts\vnstock.exe"` |
| Lỗi `VNSTOCK_SOURCE_OTP` hoặc `Session needed` | Mở lại phiên TCBS (mục 1) |
| OTP bị từ chối | Đợi mã mới trong ứng dụng rồi chạy lại `& "$HOME\.venv\Scripts\vnstock.exe" auth tcbs` |
| `Khoá chưa được cất` | Khóa dán vào có ký tự lạ; sao chép lại, chỉ lấy đúng phần khóa |
| `ai-scanner fundamentals` báo `blocked` | Chạy `& "$HOME\.venv\Scripts\vnstock.exe" keys check fhsc`; nếu khóa hết hạn thì làm mục 2 |
| Chưa rõ nguyên nhân | Chạy `& "$HOME\.venv\Scripts\vnstock.exe" doctor` |

## 6. An toàn

- Chỉ gõ OTP và khóa trong terminal của bạn. Không dán vào chat, mã nguồn, file cấu hình hay ảnh chụp màn hình.
- Khóa được cất trong Windows Credential Manager, không nằm trong thư mục dự án. Nếu từng lưu tạm khóa ra file, hãy xóa file đó.
- Nghi lộ khóa: hủy khóa trên trang của nguồn, tạo khóa mới rồi lưu lại bằng `& "$HOME\.venv\Scripts\vnstock.exe" keys set <nguồn>`.
