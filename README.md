# Nutrition & Recovery Tracker

<sub>Website hệ thống: [http://nutrition-recovery-baodd-bk.test:8000/](http://nutrition-recovery-baodd-bk.test:8000/) (chạy trên máy cục bộ)</sub>

Hệ thống web hỗ trợ theo dõi dinh dưỡng và hồi phục cho người tập luyện với mục tiêu tăng cơ hoặc giảm mỡ.

## 1. Mục tiêu

\- Ghi nhận bữa ăn và bài tập hằng ngày.  
\- Tính năng lượng, macro (protein, carb, fat) và một số chất dinh dưỡng từ cơ sở dữ liệu thực phẩm.  
\- Xem lịch sử theo ngày, tuần, tháng.  
\- Đánh giá chế độ ăn và gợi ý hồi phục sau tập (giai đoạn cải tiến).  

## 2. Tính năng

### 2.1 Phạm vi chính

| Nhóm | Tính năng |
|---|---|
| Bữa ăn | Thêm, sửa, xóa và hiển thị bữa ăn; nhập khối lượng từng món (ví dụ: 110 g cá hồi, 100 ml sữa, 2 lát táo) |
| Dinh dưỡng | Tính năng lượng, protein, carb, fat và vi chất từ cơ sở dữ liệu USDA FoodData Central |
| Món Việt | Bổ sung danh mục món ăn Việt Nam |
| Tập luyện | Thêm, sửa, xóa và hiển thị bài tập hằng ngày |
| Thống kê | Xem nhật ký theo ngày, tuần, tháng |
| Mục tiêu | Chọn mục tiêu tăng cơ hoặc giảm mỡ |
| Chỉ số cơ thể | Tính BMI, tỷ lệ mỡ cơ thể (PBF), khối lượng mỡ (BFM) và khối lượng nạc (LBM) từ hồ sơ cơ thể |

### 2.2 Cải tiến (sau khi hoàn thành hệ thống cơ bản)

| Tính năng | Mô tả |
|---|---|
| Đánh giá chế độ ăn | So sánh lượng ăn trong ngày hoặc tuần với mức tham chiếu, từ đó nhận xét đạt hoặc chưa đạt |
| Gợi ý hồi phục | Đề xuất phương án hồi phục dựa trên lượng ăn và dữ liệu tập luyện |
| Dữ liệu bổ sung | Giấc ngủ, lượng nước uống, môn thể thao, lịch sử cân nặng |

## 3. Sơ đồ hệ thống

![Sơ đồ hệ thống](docs/system-diagram.png)

## 4. Công nghệ

| Thành phần | Lựa chọn |
|---|---|
| Cơ sở dữ liệu | MySQL |
| Nguồn dữ liệu thực phẩm | USDA FoodData Central |

## 5. Cơ sở dữ liệu

### 5.1 Nguồn

Dữ liệu thực phẩm lấy từ bộ SR Legacy (phát hành tháng 04/2018) của USDA FoodData Central. Đây là phiên bản cuối của bộ này, USDA không còn cập nhật, nên số liệu không thay đổi theo thời gian.

\- Trang chủ: https://fdc.nal.usda.gov/  
\- Tải dữ liệu: https://fdc.nal.usda.gov/download-datasets  

### 5.2 Giấy phép

Theo trang chủ FoodData Central (truy cập ngày 2026-12-02), USDA tuyên bố: *"USDA FoodData Central data are in the public domain and they are not copyrighted"*. Dữ liệu được công bố theo **CC0 1.0 Universal** và *"No permission is needed for their use, but we request that users list FoodData Central as the source of the data"*.

Như vậy, dữ liệu có thể được truy cập, sử dụng, chỉnh sửa và đưa lên GitHub mà không cần xin phép. Dự án vẫn ghi rõ nguồn theo đề nghị của USDA, xem mục 5.4.

### 5.3 Tính minh bạch và khả năng kiểm chứng

| Yêu cầu | Cách đáp ứng |
|---|---|
| Không tự tạo số liệu | Giá trị dinh dưỡng được sao chép nguyên từ dữ liệu gốc. Riêng khối lượng mỗi đơn vị bằng `gram_weight` / `amount` của USDA, làm tròn 2 chữ số thập phân |
| Truy vết nguồn | Mỗi thực phẩm lưu mã `fdc_id` gốc, hiển thị ở trang chi tiết và tra cứu được tại https://fdc.nal.usda.gov/ |
| Tái tạo được | `scripts/build_food_csv.py` sinh lại các tệp dữ liệu trong `data/` từ dữ liệu gốc |
| Nạp dữ liệu rõ ràng | `python manage.py import_foods` nạp tệp CSV vào cơ sở dữ liệu; chạy lại không tạo bản ghi trùng |
| Quan sát trực tiếp | Trang **Thực phẩm** hỗ trợ tìm kiếm tiếng Việt và tiếng Anh, lọc theo nhóm và xem chi tiết kèm nguồn |
| Kiểm thử | Có unit test cho bước nạp dữ liệu; dữ liệu mẫu trong test được ghi chú là số minh họa |

Để tự kiểm tra, lấy một `fdc_id` bất kỳ trong `data/foods_sr_legacy.csv`, rồi tìm cùng mã đó trong `food.csv` và `food_nutrient.csv` của bản tải từ USDA (mã chất: 1008 năng lượng, 1003 protein, 1005 carb, 1004 fat). Các giá trị sẽ khớp nhau.

### 5.4 Trích dẫn

U.S. Department of Agriculture, Agricultural Research Service, Beltsville Human Nutrition Research Center. FoodData Central. [Internet]. [cited 2026-12-02]. Available from https://fdc.nal.usda.gov/.

### 5.5 Hạn chế

\- Cơ sở dữ liệu chỉ có nguyên liệu, không có món đã nấu như thịt kho tàu hay canh chua. Người dùng nhập từng nguyên liệu của bữa ăn, hoặc tạo món riêng bằng chức năng "món tự tạo".  
\- SR Legacy thiếu một số nguyên liệu quen thuộc ở Việt Nam, chẳng hạn rau muống. Những nguyên liệu này cần được thêm bằng "món tự tạo".  
\- Tên tiếng Việt do dự án tự dịch, vì vậy có thể chưa chính xác với các nguyên liệu ít gặp. Tên tiếng Anh gốc vẫn được hiển thị kèm theo.  
\- Khi tìm không dấu, kết quả có thể lẫn các từ chỉ khác nhau về dấu, ví dụ "chua" và "chưa".  
\- Dữ liệu xuất phát từ thực phẩm của Hoa Kỳ, nên có thể lệch so với sản phẩm cùng loại bán ở Việt Nam.  
\- Dự án chỉ chọn nguyên liệu phổ biến, không bao gồm toàn bộ 7.793 thực phẩm của SR Legacy.  

## 6. Chỉ số cơ thể

| Chỉ số | Cách tính | Ghi chú |
|---|---|---|
| BMI | cân nặng (kg) / chiều cao (m)² | Phân loại theo WHO: dưới 18,5 thiếu cân; 18,5 đến 24,9 bình thường; 25 đến 29,9 thừa cân; từ 30 béo phì |
| PBF | công thức CUN-BAE (mục 6.1) | Ước lượng |
| BFM | cân nặng × PBF / 100 | Ước lượng |
| LBM | cân nặng − BFM | Ước lượng |

### 6.1 Ước lượng PBF

Hệ thống không có số đo từ máy nên ước lượng PBF bằng công thức CUN-BAE (Gómez-Ambrosi và cộng sự, 2012):

```
PBF = −44,988 + 0,503·tuổi + 10,689·G + 3,172·BMI − 0,026·BMI²
      + 0,181·BMI·G − 0,02·BMI·tuổi − 0,005·BMI²·G + 0,00021·BMI²·tuổi
```

G = 0 với nam, G = 1 với nữ.

CUN-BAE chỉ cần BMI, tuổi và giới tính, và được kiểm chứng bằng máy Bod Pod trên hơn 6.000 người.

Lưu ý:

\- Xây dựng trên người da trắng từ 18 đến 80 tuổi; ngoài khoảng này hệ thống chỉ hiển thị BMI.  
\- Có thể lệch với người châu Á.  
\- Do sai số, PBF, BFM và LBM chỉ nên dùng để tham khảo.  

Nguồn: Gómez-Ambrosi J, et al. Clinical usefulness of a new equation for estimating body fat. Diabetes Care. 2012;35(2):383-388. doi:10.2337/dc11-1334. https://pmc.ncbi.nlm.nih.gov/articles/PMC3263863 (truy cập 2026-12-03).

## 7. Đánh giá

### 7.1 Theo ngày

Mức tải tập theo tổng số phút: nghỉ (0), nhẹ (dưới 45), vừa (45 đến 89), cao (90 đến 179), rất cao (từ 180).

| Tiêu chí | Ngưỡng | Nguồn |
|---|---|---|
| Protein | 1,4–2,0 g/kg mỗi ngày | ISSN 2017; Morton 2018 |
| Carb | 3–5 g/kg (nghỉ, nhẹ), 5–7 (vừa), 6–10 (cao), 8–12 (rất cao) | Thomas 2016 |
| Kcal | Gần đủ khi lệch không quá 10% so với mục tiêu | Quy ước dự án |
| Nước | Đồ uống 2,0 L (nam), 1,6 L (nữ); ngày tập cộng 0,4–0,8 L mỗi giờ tập | EFSA 2010; Thomas 2016 |
| Giấc ngủ | Ngủ đêm từ 7 giờ; ngủ trưa dưới 30 phút | Watson 2015; Walsh 2021 |
| Hồi phục | Ngủ đêm dưới 7 giờ là cần chú ý; kèm tải cao hoặc rất cao là cần ưu tiên nghỉ ngơi | Quy ước dự án |

### 7.2 Theo tuần

\- Tập sức mạnh từ 2 ngày; vận động ngoài gym từ 150 phút (WHO 2020).  
\- Mỗi nhóm cơ lớn tập từ 2 buổi (ACSM 2026; Schoenfeld 2016, 2019).  
\- Giấc ngủ, nước, kcal và protein trung bình, chỉ tính các ngày đã ghi.  
\- Giảm mỡ: protein từ 1,6 g/kg, thâm hụt không quá khoảng 500 kcal mỗi ngày, giảm 0,45–0,9 kg mỗi tuần (ISSN 2026; Murphy 2022; CDC).  
\- Giữ cân: protein 1,4–2,0 g/kg.  
\- Tăng cơ: protein 1,6–2,2 g/kg, dư năng lượng khoảng 10–20% (Iraki 2019).

## 8. Demo của hệ thống

Bản demo chạy trên máy cục bộ tại [http://nutrition-recovery-baodd-bk.test:8001/](http://nutrition-recovery-baodd-bk.test:8001/). Hồ sơ mẫu: nam, 24 tuổi, 172 cm, 68 kg, vận động vừa, mục tiêu tăng cơ. Dữ liệu ăn uống, giấc ngủ, nước và tập luyện được tạo mẫu cho tuần 30/11 – 05/12/2026.

| Chức năng | Liên kết |
|---|---|
| Mục tiêu dinh dưỡng | [/](http://nutrition-recovery-baodd-bk.test:8001/) |
| Nhật ký bữa ăn | [/meals/?date=2026-12-05](http://nutrition-recovery-baodd-bk.test:8001/meals/?date=2026-12-05) |
| Thống kê tuần | [/stats/?mode=week&date=2026-12-05](http://nutrition-recovery-baodd-bk.test:8001/stats/?mode=week&date=2026-12-05) |
| Hồi phục theo tuần | [/recovery/?mode=week&date=2026-12-05](http://nutrition-recovery-baodd-bk.test:8001/recovery/?mode=week&date=2026-12-05) |
| Đánh giá theo ngày | [/evaluation/?mode=day&date=2026-12-04](http://nutrition-recovery-baodd-bk.test:8001/evaluation/?mode=day&date=2026-12-04) |
| Đánh giá theo tuần | [/evaluation/?mode=week&date=2026-12-05](http://nutrition-recovery-baodd-bk.test:8001/evaluation/?mode=week&date=2026-12-05) |
| Chỉ số cơ thể | [/metrics/?date=2026-12-05](http://nutrition-recovery-baodd-bk.test:8001/metrics/?date=2026-12-05) |