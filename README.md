# Laptop Group Assistant (`D:\tool_sell_laptop_fb`)

Ứng dụng **hỗ trợ chuẩn bị nội dung & nhắc lịch đăng hội nhóm Facebook bán laptop (Bán tự động — An toàn tài khoản Meta)**.

- **Tuân thủ chính sách Meta:** Không lưu cookie/token, không tự động đăng nhập Facebook, không điều khiển trình duyệt tự bấm nút Đăng.
- **Bảo mật cá nhân:** Có màn hình **Đăng ký tài khoản chủ shop lần đầu** và **Đăng nhập** (cookie ký HMAC `HttpOnly` + mật khẩu băm `PBKDF2-SHA256`). Sau khi tạo tài khoản đầu tiên, tính năng đăng ký công khai tự động khóa để người ngoài không sử dụng được.
- **Lưu dữ liệu & ảnh bền vững trên Đám mây:** Hỗ trợ cả **SQLite** (khi chạy máy cá nhân) và **PostgreSQL** (`DATABASE_URL` — như Neon Free 1GB) để lưu toàn bộ kho máy, lịch, log và ảnh đã nén lên đám mây.

---

## Cách 1: Chạy trên máy Windows cá nhân

Nhấp đúp [run_app.bat](file:///D:/tool_sell_laptop_fb/run_app.bat) trong `D:\tool_sell_laptop_fb`, hoặc chạy:
```powershell
cd D:\tool_sell_laptop_fb
.\.venv\Scripts\python.exe start_app.py
```
Mở trình duyệt tại `http://127.0.0.1:8765`.

---

## Cách 2: Deploy miễn phí lên Đám mây (Neon Postgres + Render Free, không cần thẻ tín dụng)

1. **Tạo database PostgreSQL miễn phí vĩnh viễn trên Neon:**
   - Đăng nhập [neon.tech](https://neon.tech) (không cần thẻ tín dụng) → tạo Project mới (Free Tier **1 GB** lưu được cả database + hàng nghìn ảnh laptop đã tự nén).
   - Copy chuỗi **`Connection string`** (dạng `postgresql://...`).

2. **Đưa code lên GitHub:**
   - Push thư mục `D:\tool_sell_laptop_fb` lên 1 repo GitHub cá nhân (đã có sẵn `.gitignore` để bỏ qua `.venv/` và `data/`).

3. **Deploy lên Render Free:**
   - Đăng nhập [dashboard.render.com](https://dashboard.render.com) → chọn **New +** → **Web Service** (hoặc **Blueprint** dùng file `render.yaml` có sẵn) → kết nối repo GitHub của bạn.
   - Ở mục **Environment Variables**, thêm biến:
     - `DATABASE_URL` = dán chuỗi kết nối PostgreSQL từ **Neon** ở bước 1.
     - `CLOUD_MODE` = `1`
     - `APP_SECRET_KEY` = chuỗi ngẫu nhiên bất kỳ (nếu tạo bằng Blueprint `render.yaml` thì tự sinh sẵn).
   - Chọn gói **Free** → bấm **Deploy Web Service**.

4. **Lần đầu mở link `https://...onrender.com`:**
   - Hệ thống hiện màn hình **Thiết lập tài khoản chủ shop lần đầu** → bạn tạo tên đăng nhập & mật khẩu của riêng mình.
   - Sau đó đăng ký tự động khóa lại, chỉ mình bạn đăng nhập sử dụng được từ điện thoại hay bất kỳ máy nào!

*(Lưu ý gói Render Free: Nếu 15 phút không có truy cập, Render tự đưa app vào chế độ nghỉ và mất ~50 giây để đánh thức khi bạn mở lại link; toàn bộ dữ liệu và ảnh trong Neon vẫn nguyên vẹn.)*

---

## Chạy kiểm thử tự động

```powershell
cd D:\tool_sell_laptop_fb
.\.venv\Scripts\pytest.exe -v
```
