# Nutrition & Recovery Tracker

<sub>Website hệ thống: [http://nutrition-recovery-baodd-bk.test:8000/](http://nutrition-recovery-baodd-bk.test:8000/) (chạy trên máy cục bộ)</sub>

Website quản lý dinh dưỡng và hồi phục cho người tập luyện (mục tiêu tăng cơ / giảm mỡ), ưu tiên món ăn Việt Nam.

## 1. Mục tiêu

- Ghi lại bữa ăn và bài tập hằng ngày bằng thao tác nhập tay đơn giản
- Tự tính calo, macro (protein, carb, fat) và các thành phần dinh dưỡng từ cơ sở dữ liệu thực phẩm
- Xem lịch sử theo ngày, tuần, tháng
- Đánh giá chế độ ăn và gợi ý hồi phục sau tập (giai đoạn cải tiến)

## 2. Tính năng

### 2.1 Phạm vi chính

| Nhóm | Tính năng |
|---|---|
| Bữa ăn | Thêm, sửa, xóa, hiển thị bữa ăn; nhập khối lượng từng món (vd: 110 g cá hồi, 100 ml sữa, 2 lát táo) |
| Dinh dưỡng | Tự tính calo, protein, carb, fat và vi chất từ cơ sở dữ liệu USDA FoodData Central |
| Món Việt | Bổ sung danh mục món ăn Việt Nam vào cơ sở dữ liệu |
| Tập luyện | Thêm, sửa, xóa, hiển thị bài tập mỗi ngày |
| Thống kê | Xem nhật ký theo ngày, tuần, tháng |
| Mục tiêu | Chọn mục tiêu tăng cơ hoặc giảm mỡ |

### 2.2 Cải tiến (sau khi hệ thống cơ bản hoạt động)

| Tính năng | Mô tả |
|---|---|
| Đánh giá chế độ ăn | So sánh lượng ăn của ngày hoặc tuần với mức tham chiếu ăn uống lành mạnh, kết luận tốt hoặc chưa tốt |
| Gợi ý hồi phục | Đề xuất hồi phục sau tập dựa trên lượng ăn và dữ liệu tập luyện |
| Dữ liệu bổ sung | Giấc ngủ, lượng nước, môn thể thao đã tập, lịch sử cân nặng |

## 3. Sơ đồ hệ thống

![Sơ đồ hệ thống](docs/system-diagram.png)

## 4. Công nghệ

| Thành phần | Lựa chọn |
|---|---|
| Cơ sở dữ liệu | MySQL |
| Nguồn dữ liệu thực phẩm | USDA FoodData Central |
