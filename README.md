# Nutrition & Recovery Tracker

<sub>Website hệ thống: [http://nutrition-recovery-baodd-bk.test:8000/](http://nutrition-recovery-baodd-bk.test:8000/) (chạy trên máy cục bộ)</sub>

Website quản lý dinh dưỡng và hồi phục cho người tập luyện (mục tiêu tăng cơ / giảm mỡ), ưu tiên món ăn Việt Nam.

## 1. Mục tiêu

\- Ghi lại bữa ăn và bài tập hằng ngày bằng thao tác nhập tay đơn giản  
\- Tự tính calo, macro (protein, carb, fat) và các thành phần dinh dưỡng từ cơ sở dữ liệu thực phẩm  
\- Xem lịch sử theo ngày, tuần, tháng  
\- Đánh giá chế độ ăn và gợi ý hồi phục sau tập (giai đoạn cải tiến)  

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

## 5. Cơ sở dữ liệu

### 5.1 Nguồn

USDA FoodData Central, loại **SR Legacy** (bản 04/2018). Đây là bản cuối cùng của loại dữ liệu này, USDA ghi rõ sẽ không cập nhật nữa, nên số liệu ổn định và có thể kiểm chứng lâu dài.

\- Trang chủ: https://fdc.nal.usda.gov/  
\- Tải dữ liệu: https://fdc.nal.usda.gov/download-datasets  

### 5.2 Giấy phép

Theo trang chủ FoodData Central (truy cập 2026-12-02), USDA ghi: *"USDA FoodData Central data are in the public domain and they are not copyrighted"*, được công bố theo **CC0 1.0 Universal**, và *"No permission is needed for their use, but we request that users list FoodData Central as the source of the data"*.

Như vậy dữ liệu được phép truy cập, sử dụng, chỉnh sửa và đưa lên GitHub mà không cần xin phép. Việc ghi nguồn là đề nghị của USDA, và dự án thực hiện ở mục 5.5.

### 5.3 Đã chỉnh sửa

Bộ dữ liệu trong thư mục `data/` là **bản đã chỉnh sửa**, không phải bản chính thức của USDA:

\- Chỉ giữ 7 chất: năng lượng (kcal), protein, carb, fat, chất xơ, đường, natri.  
\- Chuyển về **một dòng mỗi thực phẩm**, giá trị tính trên **100 g**.  
\- Thêm trường `state` (raw / cooked / other) suy ra từ tên món.  
\- Lọc còn **306 nguyên liệu** thông dụng (15 nhóm thực phẩm; 163 món sống, 63 món chín, 80 món khác) kèm **775 đơn vị** quy đổi ra gram (chén, miếng...). Tiêu chí lọc nằm trong `scripts/build_food_csv.py`: chỉ lấy nguyên liệu (thịt, cá, trứng sữa, rau củ, trái cây, ngũ cốc, đậu hạt, dầu mỡ, gia vị cơ bản), bỏ nhãn hàng, bỏ món chế biến sẵn, bỏ các dòng chỉ khác nhau về cấp loại của USDA.  
\- Thêm **tên tiếng Việt** cho từng nguyên liệu (`data/food_names_vi.csv`) để người dùng tìm bằng tiếng Việt, có dấu hoặc không dấu. Tên 15 nhóm thực phẩm cũng được dịch khi hiển thị (`tracker/services/categories.py`), còn CSDL giữ nguyên tên nhóm gốc của USDA để truy vết. Đây là bản dịch của dự án, chỉ dịch tên, không đụng tới số liệu dinh dưỡng.  
\- Giá trị USDA để trống thì để trống, không điền số 0 hay số ước đoán.  

### 5.4 Minh bạch và kiểm chứng được

| Yêu cầu | Cách dự án đáp ứng |
|---|---|
| Không bịa số liệu | Giá trị dinh dưỡng được sao chép nguyên từ file gốc của USDA, không tính lại. Riêng gram mỗi đơn vị = `gram_weight` / `amount` của USDA, làm tròn 2 chữ số |
| Truy vết được | Mỗi món lưu mã `fdc_id` gốc, hiển thị trên trang chi tiết; có thể tra lại trên https://fdc.nal.usda.gov/ |
| Tái tạo được | `scripts/build_food_csv.py` tạo ra đúng các file dữ liệu dinh dưỡng trong `data/` từ dữ liệu gốc; tiêu chí lọc nằm ngay trong script |
| Nạp vào hệ thống rõ ràng | `python manage.py import_foods` nạp file CSV vào MySQL, chạy lại không tạo bản trùng |
| Nhìn thấy được | Trang **Thực phẩm** trong website có tìm kiếm tiếng Việt/tiếng Anh, lọc theo nhóm và xem chi tiết từng món cùng nguồn |
| Có kiểm thử | Unit test cho bước nạp dữ liệu (dữ liệu mẫu trong test ghi rõ là minh họa) |

Cách tự kiểm chứng: lấy một `fdc_id` bất kỳ trong `data/foods_sr_legacy.csv`, đối chiếu với các file `food.csv` và `food_nutrient.csv` trong bản tải về từ USDA (nutrient id: 1008 năng lượng, 1003 protein, 1005 carb, 1004 fat), các giá trị sẽ trùng khớp.

### 5.5 Trích dẫn

U.S. Department of Agriculture, Agricultural Research Service, Beltsville Human Nutrition Research Center. FoodData Central. [Internet]. [cited 2026-12-02]. Available from https://fdc.nal.usda.gov/.

### 5.6 Hạn chế

\- Dữ liệu chỉ gồm **nguyên liệu**, chưa có món ăn đã nấu như thịt kho tàu hay canh chua. Người dùng nhập nguyên liệu của bữa ăn; món tự nấu có thể được thêm bằng chức năng "món tự tạo" (F4).  
\- Một số nguyên liệu Việt Nam không có trong SR Legacy, ví dụ rau muống. Cần thêm bằng món tự tạo.  
\- Tên tiếng Việt do dự án tự dịch từ tên USDA, có thể chưa chuẩn với một số loại ít gặp; bản gốc tiếng Anh vẫn được giữ và hiển thị bên dưới.  
\- Tìm không dấu có thể ra thêm kết quả không mong muốn khi hai từ chỉ khác dấu (ví dụ "chua" và "chưa").  
\- SR Legacy là dữ liệu của Mỹ, một số thực phẩm có thể khác sản phẩm bán tại Việt Nam.  
\- Bộ lọc ưu tiên món thông dụng nên không bao quát toàn bộ 7.793 món của SR Legacy.  
