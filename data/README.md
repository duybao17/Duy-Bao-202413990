# Dữ liệu thực phẩm

Bản đã chỉnh sửa từ USDA FoodData Central, loại SR Legacy (04/2018), giấy phép CC0 1.0. Đây không phải bản chính thức của USDA.

| File | Nội dung |
|---|---|
| `foods_sr_legacy.csv` | 306 nguyên liệu, một dòng mỗi món, giá trị trên 100 g |
| `food_units_sr_legacy.csv` | 775 đơn vị quy đổi (gram cho mỗi một đơn vị) |
| `food_names_vi.csv` | Tên tiếng Việt cho từng nguyên liệu (`fdc_id,name_vi`). Bản dịch của dự án, không phải của USDA |

Cột `foods_sr_legacy.csv`: `fdc_id`, `ndb_number`, `description`, `category`, `state`, `kcal`, `protein_g`, `carb_g`, `fat_g`, `fiber_g`, `sugar_g`, `sodium_mg`. Ô trống nghĩa là USDA không có giá trị.

Tái tạo: `python scripts/build_food_csv.py <thư mục SR Legacy đã giải nén> --out data`

Nạp vào CSDL: `python manage.py import_foods`

Chi tiết nguồn, giấy phép và cách kiểm chứng: xem mục 5 của README ở thư mục gốc.
