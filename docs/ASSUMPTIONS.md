# Project assumptions

Values below are project choices, not medical advice. They are used by `services/` and shown to users.

| Item | Value | Note |
|---|---|---|
| Default fat share | 25% of target kcal | Fat = % x kcal / 9 |
| Default protein factor | 1.6 g/kg | Within ISSN range 1.4-2.0 g/kg for active people |
| Kcal adjustment: lose fat | -500 kcal vs TDEE | Never below BMR |
| Kcal adjustment: maintain | 0 | |
| Kcal adjustment: gain muscle | +300 kcal vs TDEE | |

## Chỉ số cơ thể (BMI, PBF, BFM, LBM)

Các chỉ số này chỉ dùng để THEO DÕI và hiển thị. Chúng KHÔNG được dùng để tính mục tiêu dinh dưỡng: protein mục tiêu tính theo cân nặng (1,6 g/kg), không theo LBM; kcal mục tiêu không dùng BMI hay PBF. Chỉ mang tính tham khảo, không phải lời khuyên y tế. Giá trị lấy theo hồ sơ hiện tại (hệ thống chưa lưu lịch sử cân nặng).

| Chỉ số | Công thức | Ghi chú |
|---|---|---|
| BMI | kg / (m)^2 | Phân loại WHO người lớn: < 18,5 thiếu cân; 18,5 đến < 25 bình thường; 25 đến < 30 thừa cân; >= 30 béo phì |
| PBF (% mỡ) | CUN-BAE (bên dưới) | Ước lượng; chỉ áp dụng khi 18 <= tuổi <= 80, ngoài khoảng đó hiện "chưa ước lượng"; kết quả ngoài (0, 100) cũng không hiển thị |
| BFM (khối lượng mỡ) | cân nặng x PBF / 100 | Kế thừa sai số của PBF |
| LBM (khối lượng nạc) | cân nặng - BFM | Hiển thị kèm % BFM và % LBM trên cân nặng |

Công thức CUN-BAE (Clínica Universidad de Navarra - Body Adiposity Estimator):

BF% = -44,988 + 0,503 x tuổi + 10,689 x g + 3,172 x BMI - 0,026 x BMI^2 + 0,181 x BMI x g - 0,02 x BMI x tuổi - 0,005 x BMI^2 x g + 0,00021 x BMI^2 x tuổi

- Nguồn: Gomez-Ambrosi J. và cs., Diabetes Care 2012;35(2):383-388, doi:10.2337/dc11-1334.
- Mã giới tính g trong công thức: nam = 0, nữ = 1. Trong BodyProfile mã là 'M'/'F' nên code ánh xạ 'F' -> 1, 'M' -> 0 (không dùng trực tiếp).
- Tuổi tính bằng năm; BMI tính bằng kg/m^2.
- Lý do chọn: chỉ cần cân nặng, chiều cao, tuổi, giới tính (đã có trong hồ sơ); được kiểm chứng với phép đo Bod Pod trên 6.510 người (nhóm phát triển) và 1.149 người (nhóm kiểm chứng), tương quan r = 0,89 và 0,90, sai số chuẩn của ước lượng (SEE) 4,6 đến 4,7 điểm phần trăm.
- Hạn chế: phát triển trên người da trắng 18 đến 80 tuổi; cần thận trọng khi áp dụng cho người châu Á (cùng BMI thường có tỷ lệ mỡ khác). Sai số khoảng 4 đến 5 điểm phần trăm nên chỉ nên xem là ước lượng, không thay cho đo trực tiếp. BMI không phân biệt mỡ và cơ.
