# SPEC v5: Cảnh báo giá trong phiên (S18–S20)

- **Trạng thái:** Bản nháp, ngày 2026-12-28, §3 đã được chủ dự án chốt cùng ngày. Chưa có dòng code nào; bước kế tiếp là S18.
- **Dựa trên:** [SPEC v4](SPEC-v4-external-alerts.md) và [ADR-012](../adr/ADR-012-phone-channels.md) (gửi tin qua Telegram, Zalo).
- **Bản chất:** báo rằng giá đã chạm một mức **bạn đã đặt trước**. Không đặt lệnh, không khuyến nghị.

## 1. Kết luận của nhóm

1. **Làm được với TCBS**, không cần nguồn mới. Thư viện trên máy đã có luồng khớp lệnh thời gian thực (`match`) của TCBS, và chặn sẵn các kênh đặt lệnh và tài khoản.
2. **Chỉ theo dõi mã đang nắm, thiết lập mua đang mở và mã theo dõi**, không quét toàn thị trường.
3. **Tin trong phiên khác với trạng thái cuối ngày.** Quy tắc cắt lỗ hiện tính theo giá **đóng cửa**. Giá chạm mức cắt lỗ lúc 10:00 rồi hồi lại thì cuối ngày vị thế vẫn là "đang nắm". Vì vậy tin trong phiên chỉ nói "đã chạm", không đổi trạng thái.
4. **Rủi ro chính là nhiễu và im lặng giả.** Mỗi mức chỉ báo một lần mỗi phiên, và phải báo khi mất kết nối.

## 2. Căn cứ

| Phương án | Ưu điểm | Nhược điểm |
|---|---|---|
| **Luồng `match` của TCBS** (WebSocket) | Gần như tức thời; một kết nối cho nhiều mã | Phải giữ kết nối, tự nối lại; chưa thử trên máy này |
| Hỏi giá định kỳ (`quote`) mỗi 1 phút | Đơn giản, dễ kiểm thử | Bỏ sót cú chạm ngắn; tốn lượt gọi |

**Đề xuất:** dùng luồng `match`. Khi mất kết nối quá 1 phút thì chuyển sang hỏi giá định kỳ cho tới khi nối lại được.

Điều kiện vận hành: máy bật và không ngủ suốt phiên, phiên TCBS mở **trước 9:00** (hiện chỉ cần trước 15:40).

## 3. Quyết định cần chủ dự án

| # | Câu hỏi | Đề xuất | Chủ dự án chốt (2026-12-28) |
|---|---|---|---|
| E1 | Báo những sự kiện nào? | Ba loại ở §4, F16.2 | Đồng ý |
| E2 | "Gần mức cắt lỗ" là bao xa? | 1% (EXPERIMENTAL) | **5%** |
| E3 | Máy có bật được suốt 9:00–15:00 các ngày giao dịch không? | Bắt buộc. Nếu không, spec này không có giá trị | Có |
| E4 | Số tin tối đa mỗi ngày? | 15, phần còn lại gộp vào một tin | Đồng ý |

## 4. Yêu cầu chức năng

- **F16.1** Lệnh `ai-scanner watch-live`, chạy 8:55 đến 15:00 ngày giao dịch. Chỉ một tiến trình được chạy cùng lúc.
- **F16.2** Ba loại tin:
  - vị thế đang nắm: giá khớp **chạm hoặc xuống dưới** mức cắt lỗ, hoặc còn cách trong E2;
  - vị thế đang nắm: giá khớp chạm mục tiêu trong kế hoạch;
  - thiết lập mua: giá mở cửa vượt mức tối đa, tức là **bỏ qua, không mua đuổi**.
- **F16.3** Mỗi (mã, loại, mức giá) báo tối đa một lần mỗi phiên, kể cả khi khởi động lại.
- **F16.4** Tin ghi giờ khớp và giá khớp, có dòng "Trạng thái chính thức tính theo giá đóng cửa". Nếu cổ phiếu chưa về tài khoản thì ghi "chưa bán được hôm nay".
- **F16.5** Nếu mất dữ liệu quá 3 phút trong giờ giao dịch, báo một tin. Khi có lại dữ liệu, báo một tin.
- **F16.6** Đầu phiên gửi một tin "Đang theo dõi N mã". Không có tin này nghĩa là chưa chạy.
- **F16.7** Giá trong phiên **không** ghi vào kho giá cuối ngày, để không ảnh hưởng phân tích.
- **F16.8** Mã có giá tham chiếu lệch bất thường so với giá đóng cửa đã lưu (chia cổ tức, tách cổ phiếu) thì **không** báo chạm mức; thay vào đó báo "cần kiểm tra mức cắt lỗ".

## 5. Tiêu chí nghiệm thu

| # | Cho / Khi / Thì |
|---|---|
| A-F16-a | Giá dao động quanh mức cắt lỗ 20 lần, thì có đúng một tin |
| A-F16-b | Khởi động lại giữa phiên, thì không gửi lại tin đã gửi |
| A-F16-c | Mất kết nối 5 phút, thì có đúng một tin mất và một tin có lại |
| A-F16-d | Ngày giao dịch không hưởng quyền, thì không báo chạm cắt lỗ sai |
| A-F16-e | Sau một phiên theo dõi, kho giá cuối ngày không thay đổi |
| A-F16-f | Phát lại một phiên đã ghi, thì danh sách tin khớp với kết quả tính tay |

## 6. Thứ tự

| Lát | Nội dung | Xong khi |
|---|---|---|
| S18 | Thử luồng TCBS một phiên thật, chỉ ghi lại, chưa gửi tin | Biết độ trễ, số lần mất kết nối, và có bản ghi để kiểm thử |
| S19 | Quy tắc F16.2 đến F16.8, kiểm thử bằng bản ghi | A-F16-a đến f đạt |
| S20 | Lịch chạy 8:55, nhắc OTP buổi sáng, chạy thật | 5 phiên liên tiếp không có tin sai |

S18 cần phiên TCBS đang mở trong giờ giao dịch. Kết quả S18 có thể làm thay đổi §2.

## 7. Rủi ro

| Rủi ro | Xử lý |
|---|---|
| Tin tức thời thúc đẩy bán hoảng loạn | Chỉ báo mức đã đặt từ trước; một lần mỗi mức; nhắc quy tắc giá đóng cửa |
| Máy ngủ giữa phiên | Tin đầu phiên và tin mất dữ liệu; hướng dẫn tắt chế độ ngủ |
| Điều khoản TCBS 3(c) | Cùng quyết định với ADR-012. Giá thời gian thực nhạy cảm hơn giá đóng cửa, nên hỏi rõ TCBS cả việc này |
| Hết hạn mức Zalo | Giới hạn E4; ưu tiên Telegram cho tin trong phiên |
