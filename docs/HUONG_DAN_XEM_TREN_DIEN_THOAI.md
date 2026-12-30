# Hướng dẫn xem web trên điện thoại

Điện thoại xem được đúng trang web đang chạy trên máy tính của bạn, với dữ liệu thật, qua mạng riêng Tailscale. Không có gì được đăng lên Internet.

- Trên điện thoại **chỉ xem**. Muốn ghi giao dịch hay cắt lỗ thì dùng máy tính.
- Máy tính phải **đang bật, không ngủ**, và web phải đang chạy.
- Chỉ tài khoản Tailscale của bạn xem được.

## 1. Cài đặt (một lần)

1. Tạo tài khoản và cài Tailscale trên **máy tính** từ trang `tailscale.com/download`, rồi đăng nhập.
2. Cài ứng dụng **Tailscale** trên **điện thoại**, đăng nhập **cùng tài khoản**.
3. Mở PowerShell mới trên máy tính, bật chuyển tiếp:

   ```powershell
   tailscale serve --bg 8765
   ```

   Lần đầu, lệnh có thể in một đường dẫn để bật HTTPS: mở ra và đồng ý. Lưu ý: **tên máy** của bạn sẽ nằm trong danh sách chứng chỉ công khai (chỉ tên, không có nội dung). Nếu tên máy chứa thông tin riêng, đổi tên trong trang quản trị Tailscale trước.

4. Lệnh in ra địa chỉ dạng `https://ten-may.tail1234.ts.net`. Khai địa chỉ đó (bỏ `https://` và dấu `/` cuối) cùng tài khoản Tailscale của bạn:

   ```powershell
   [Environment]::SetEnvironmentVariable('AIS_REMOTE__HOST', 'ten-may.tail1234.ts.net', 'User')
   [Environment]::SetEnvironmentVariable('AIS_REMOTE__LOGIN', 'tai-khoan-tailscale-cua-ban', 'User')
   ```

   Tài khoản là tên hiện trong ứng dụng Tailscale, thường là địa chỉ email.

5. Đóng PowerShell, mở lại, rồi khởi động lại web:

   ```powershell
   cd d:\AI\VN_Stock_Scanner
   .\scripts\web.ps1 restart
   ```

6. Trên điện thoại, bật Tailscale rồi mở `https://ten-may.tail1234.ts.net`. Có thể thêm trang vào màn hình chính.

## 2. Tự chạy web khi đăng nhập Windows (tùy chọn)

```powershell
$s = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Startup'))\AI Stock Scanner web.lnk")
$s.TargetPath = 'powershell.exe'
$s.Arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "D:\AI\VN_Stock_Scanner\scripts\web.ps1" start -NoBrowser'
$s.Save()
```

Muốn bỏ thì xóa tệp đó trong thư mục Startup. Phần chuyển tiếp của Tailscale tự bật lại sau khi khởi động máy.

## 3. Khi không vào được

| Hiện gì | Cách xử lý |
|---|---|
| Không mở được trang | Kiểm tra máy tính có đang ngủ, Tailscale trên cả hai máy đã bật, web đang chạy (`.\scripts\web.ps1 status`) |
| "Sai địa chỉ" | `AIS_REMOTE__HOST` chưa khai hoặc khác địa chỉ mà `tailscale serve status` in ra; sửa rồi khởi động lại web |
| "Tài khoản này không được xem" | `AIS_REMOTE__LOGIN` khác tài khoản đang đăng nhập trên điện thoại |
| "Từ xa chỉ xem được" | Đúng thiết kế: thao tác ghi chỉ làm trên máy tính |

## 4. Tắt

```powershell
tailscale serve reset
```

**Đừng dùng `tailscale funnel`**: lệnh đó mở ra Internet. Web sẽ từ chối người lạ, nhưng không có lý do để mở.
