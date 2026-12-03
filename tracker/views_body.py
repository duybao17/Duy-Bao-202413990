"""Metrics map page: links profile -> body metrics -> nutrition targets -> day log.
Every query is scoped to request.user."""
from datetime import date, timedelta

from django.shortcuts import render

from .body_helpers import metrics_for_profile
from .models import BodyProfile
from .services import meals, nutrition
from .views_meals import _targets, day_summary, parse_day

# Plain-language explanations shown when a node is selected.
# Reference only; not medical advice.
EXPLAIN = {
    'weight': dict(what='Cân nặng bạn nhập trong hồ sơ.', formula='Nhập tay (kg).',
                   why='Là đầu vào của BMI, BFM, LBM, BMR và protein mục tiêu.',
                   limit='Hệ thống chưa lưu lịch sử cân nặng; khi sửa hồ sơ, mọi số ở các cột sau đổi theo, kể cả khi xem ngày cũ.'),
    'height': dict(what='Chiều cao bạn nhập trong hồ sơ.', formula='Nhập tay (cm).',
                   why='Dùng cho BMI và BMR.', limit='Sai lệch vài cm làm BMI và BMR lệch theo.'),
    'age': dict(what='Tuổi tính từ ngày sinh trong hồ sơ.', formula='Năm hiện tại trừ năm sinh, trừ 1 nếu chưa qua sinh nhật.',
                why='Dùng cho BMR và ước lượng PBF.', limit='Công thức PBF chỉ áp dụng cho tuổi 18 đến 80.'),
    'sex': dict(what='Giới tính trong hồ sơ (nam hoặc nữ).', formula='Chọn trong hồ sơ.',
                why='Công thức BMR và PBF dùng hệ số riêng cho nam và nữ.',
                limit='Hệ thống chỉ có hai lựa chọn này vì các công thức được xây dựng như vậy.'),
    'activity': dict(what='Mức vận động trung bình trong tuần.', formula='Hệ số từ 1,2 đến 1,9 nhân với BMR để ra TDEE.',
                     why='Quyết định phần năng lượng tiêu hao ngoài nghỉ ngơi.',
                     limit='Chọn theo cảm nhận nên dễ lệch; đây là giả định của dự án.'),
    'goal': dict(what='Mục tiêu: giảm mỡ, giữ cân hoặc tăng cơ.', formula='Kcal mục tiêu = TDEE + mức điều chỉnh (-500, 0, +300 kcal); không thấp hơn BMR.',
                 why='Quyết định kcal mục tiêu của ngày.', limit='Mức điều chỉnh là giả định của dự án, không phải khuyến nghị y tế.'),
    'bmi': dict(what='Chỉ số khối cơ thể, so cân nặng với chiều cao.', formula='BMI = cân nặng (kg) / chiều cao (m)^2. Phân loại WHO cho người lớn: dưới 18,5 thiếu cân; 18,5 đến dưới 25 bình thường; 25 đến dưới 30 thừa cân; từ 30 béo phì.',
                why='Cho cái nhìn nhanh về cân nặng so với chiều cao khi theo dõi qua thời gian.',
                limit='BMI không phân biệt mỡ và cơ nên có thể lệch ở người tập luyện nhiều. Chỉ là chỉ số theo dõi, không dùng để tính mục tiêu và không phải chẩn đoán.'),
    'pbf': dict(what='Tỷ lệ mỡ cơ thể (PBF), ở đây là ước lượng từ BMI, tuổi, giới tính.', formula='Công thức CUN-BAE (Gómez-Ambrosi và cs., Diabetes Care 2012): BF% = -44,988 + 0,503·tuổi + 10,689·g + 3,172·BMI - 0,026·BMI² + 0,181·BMI·g - 0,02·BMI·tuổi - 0,005·BMI²·g + 0,00021·BMI²·tuổi, với g = 0 (nam), 1 (nữ).',
                why='Cho biết phần cân nặng đến từ mỡ, thông tin mà cân nặng đơn thuần không có.',
                limit='Là ước lượng, sai số khoảng 4 đến 5 điểm phần trăm; phát triển trên người da trắng 18 đến 80 tuổi nên cần thận trọng với người châu Á. Không thay thế đo trực tiếp. Chỉ để theo dõi, không dùng để tính mục tiêu.'),
    'bfm': dict(what='Khối lượng mỡ ước lượng (BFM).', formula='BFM = cân nặng × PBF / 100.',
                why='Giúp thấy thay đổi của phần mỡ khi theo dõi cùng một mục tiêu.',
                limit='Kế thừa sai số của PBF. Chỉ để theo dõi, không dùng để tính mục tiêu.'),
    'lbm': dict(what='Khối lượng nạc ước lượng (LBM), gồm cơ, xương, nước và các mô khác ngoài mỡ.', formula='LBM = cân nặng - BFM.',
                why='Giúp thấy phần cân nặng không phải mỡ, hữu ích khi mục tiêu là tăng cơ.',
                limit='Kế thừa sai số của PBF. Protein mục tiêu trong hệ thống tính theo cân nặng, không theo LBM.'),
    'bmr': dict(what='Năng lượng cơ thể tiêu hao khi nghỉ ngơi trong một ngày.', formula='Mifflin-St Jeor: 10×kg + 6,25×cm - 5×tuổi, rồi +5 (nam) hoặc -161 (nữ).',
                why='Là nền để tính TDEE và là mức sàn của kcal mục tiêu.', limit='Là ước lượng cho người trưởng thành, sai khác theo từng người.'),
    'tdee': dict(what='Tổng năng lượng tiêu hao cả ngày, gồm vận động.', formula='TDEE = BMR × hệ số vận động (1,2 đến 1,9).',
                 why='Là mốc để đặt kcal mục tiêu theo mục tiêu của bạn.', limit='Hệ số vận động là giá trị chọn gần đúng.'),
    'kcal_t': dict(what='Lượng kcal nên nạp mỗi ngày theo mục tiêu.', formula='TDEE + mức điều chỉnh theo mục tiêu; không thấp hơn BMR.',
                   why='Là mốc để so với kcal đã ăn.', limit='Mức điều chỉnh là giả định của dự án.'),
    'protein_t': dict(what='Lượng protein mục tiêu mỗi ngày.', formula='1,6 g/kg × cân nặng (nằm trong khoảng 1,4 đến 2,0 g/kg của ISSN).',
                      why='Protein hỗ trợ duy trì và xây dựng khối cơ.', limit='Tính theo cân nặng, không theo LBM hay PBF; hệ số 1,6 là giả định của dự án.'),
    'carb_t': dict(what='Lượng carb mục tiêu mỗi ngày.', formula='Carb = (kcal - 4×protein - 9×fat) / 4.',
                   why='Phần năng lượng còn lại sau protein và fat.', limit='Phụ thuộc vào hai giả định protein và fat.'),
    'fat_t': dict(what='Lượng fat mục tiêu mỗi ngày.', formula='Fat = 25% × kcal / 9.',
                  why='Là một phần năng lượng cần có trong khẩu phần.', limit='Tỷ lệ 25% là giả định của dự án.'),
    'kcal_e': dict(what='Tổng kcal bạn đã ghi trong nhật ký của ngày đang chọn.', formula='Cộng kcal các dòng món trong cả ngày (gram / 100 × kcal trên 100 g).',
                   why='So với mục tiêu để biết ngày đó ăn nhiều hay ít.', limit='Chỉ tính các món đã ghi; ngày chưa ghi sẽ là 0%.'),
    'protein_e': dict(what='Protein đã ăn trong ngày đang chọn.', formula='Cộng protein các dòng món.', why='So với protein mục tiêu.', limit='Dựa trên dữ liệu thực phẩm và số gram bạn nhập.'),
    'carb_e': dict(what='Carb đã ăn trong ngày đang chọn.', formula='Cộng carb các dòng món.', why='So với carb mục tiêu.', limit='Dựa trên dữ liệu thực phẩm và số gram bạn nhập.'),
    'fat_e': dict(what='Fat đã ăn trong ngày đang chọn.', formula='Cộng fat các dòng món.', why='So với fat mục tiêu.', limit='Dựa trên dữ liệu thực phẩm và số gram bạn nhập.'),
}

# (from, to, label, kind): only relations that exist in the calculations.
# kind 'track' = the target is a tracking metric (not used for targets).
EDGES = [
    ('weight', 'bmi', 'kg ÷ m²', 'track'), ('height', 'bmi', 'kg ÷ m²', 'track'),
    ('bmi', 'pbf', 'CUN-BAE', 'track'), ('age', 'pbf', 'CUN-BAE', 'track'), ('sex', 'pbf', 'CUN-BAE', 'track'),
    ('weight', 'bfm', 'cân nặng × PBF', 'track'), ('pbf', 'bfm', 'cân nặng × PBF', 'track'),
    ('weight', 'lbm', 'cân nặng − BFM', 'track'), ('bfm', 'lbm', 'cân nặng − BFM', 'track'),
    ('weight', 'bmr', 'Mifflin-St Jeor', 'core'), ('height', 'bmr', 'Mifflin-St Jeor', 'core'),
    ('age', 'bmr', 'Mifflin-St Jeor', 'core'), ('sex', 'bmr', 'Mifflin-St Jeor', 'core'),
    ('bmr', 'tdee', 'BMR × hệ số', 'core'), ('activity', 'tdee', 'BMR × hệ số', 'core'),
    ('tdee', 'kcal_t', 'TDEE + điều chỉnh', 'core'), ('goal', 'kcal_t', 'TDEE + điều chỉnh', 'core'),
    ('weight', 'protein_t', '1,6 g/kg', 'core'),
    ('kcal_t', 'fat_t', '25% kcal ÷ 9', 'core'),
    ('kcal_t', 'carb_t', 'phần kcal còn lại ÷ 4', 'core'), ('protein_t', 'carb_t', 'phần kcal còn lại ÷ 4', 'core'),
    ('fat_t', 'carb_t', 'phần kcal còn lại ÷ 4', 'core'),
    ('kcal_t', 'kcal_e', 'đã ăn / mục tiêu', 'core'), ('protein_t', 'protein_e', 'đã ăn / mục tiêu', 'core'),
    ('carb_t', 'carb_e', 'đã ăn / mục tiêu', 'core'), ('fat_t', 'fat_e', 'đã ăn / mục tiêu', 'core'),
]


def _node(id_, title, value, unit='', sub='', icon='bi-circle', **extra):
    return dict(id=id_, title=title, value=value, unit=unit, sub=sub, icon=icon, **extra)


def metrics_view(request):
    day = parse_day(request.GET.get('date'))
    ctx = {'day': day, 'prev_day': day - timedelta(days=1), 'next_day': day + timedelta(days=1),
           'is_today': day == date.today()}
    body = BodyProfile.objects.filter(user=request.user).first()
    t = _targets(request.user, date.today())
    if body is None or t is None:
        return render(request, 'tracker/metrics.html', ctx)

    today = date.today()
    age = nutrition.age_on(body.birth_date, today)
    m = metrics_for_profile(body, today)
    rows, total = day_summary(request.user, day)
    logged = any(r['lines'] for r in rows)
    r1 = nutrition.round1

    def eaten(id_, title, value, target, unit, icon, color):
        pct = meals.percent_of(value, target)
        return _node(id_, title, f'{r1(value)} / {r1(target)}', unit,
                     sub=f'{pct}%' if logged else '0% · chưa ghi bữa ăn', icon=icon,
                     pct=pct, bar=min(pct, 100), color=color, over=pct > 100)

    na = 'chưa ước lượng'
    cols = [
        ('Hồ sơ', 'profile', [
            _node('weight', 'Cân nặng', body.weight_kg, 'kg', icon='bi-speedometer'),
            _node('height', 'Chiều cao', body.height_cm, 'cm', icon='bi-rulers'),
            _node('age', 'Tuổi', age, 'tuổi', icon='bi-calendar3'),
            _node('sex', 'Giới tính', body.get_sex_display(), icon='bi-gender-ambiguous'),
            _node('activity', 'Mức vận động', nutrition.ACTIVITY_FACTORS[body.activity_level], 'hệ số',
                  sub=body.get_activity_level_display().split(' (')[0], icon='bi-person-walking'),
            _node('goal', 'Mục tiêu', body.get_goal_display(), icon='bi-bullseye'),
        ]),
        ('Chỉ số cơ thể', 'body', [
            _node('bmi', 'BMI', m.bmi, 'kg/m²', sub=m.bmi_category, icon='bi-rulers'),
            _node('pbf', 'PBF', m.pbf if m.pbf is not None else '—', '% (ước lượng)' if m.pbf is not None else '',
                  sub='CUN-BAE' if m.pbf is not None else na, icon='bi-percent'),
            _node('bfm', 'BFM', m.bfm if m.bfm is not None else '—', 'kg' if m.bfm is not None else '',
                  sub=f'{m.bfm_pct}% cân nặng' if m.bfm is not None else na, icon='bi-droplet-half'),
            _node('lbm', 'LBM', m.lbm if m.lbm is not None else '—', 'kg' if m.lbm is not None else '',
                  sub=f'{m.lbm_pct}% cân nặng' if m.lbm is not None else na, icon='bi-heart-pulse'),
        ]),
        ('Mục tiêu dinh dưỡng', 'target', [
            _node('bmr', 'BMR', round(t.bmr), 'kcal', icon='bi-lightning-charge-fill'),
            _node('tdee', 'TDEE', round(t.tdee), 'kcal', icon='bi-activity'),
            _node('kcal_t', 'Kcal mục tiêu', round(t.kcal), 'kcal', icon='bi-fire'),
            _node('protein_t', 'Protein', r1(t.protein_g), 'g', icon='bi-egg-fried'),
            _node('carb_t', 'Carb', r1(t.carb_g), 'g', icon='bi-basket2-fill'),
            _node('fat_t', 'Fat', r1(t.fat_g), 'g', icon='bi-droplet-half'),
        ]),
        (f'Nhật ký {day:%d/%m/%Y}', 'eaten', [
            eaten('kcal_e', 'Kcal đã ăn', total.kcal, t.kcal, 'kcal', 'bi-fire', '#ff6b35'),
            eaten('protein_e', 'Protein đã ăn', total.protein, t.protein_g, 'g', 'bi-egg-fried', '#3ecf7a'),
            eaten('carb_e', 'Carb đã ăn', total.carb, t.carb_g, 'g', 'bi-basket2-fill', '#1ec8d8'),
            eaten('fat_e', 'Fat đã ăn', total.fat, t.fat_g, 'g', 'bi-droplet-half', '#b06ad8'),
        ]),
    ]
    nodes = [n for _, _, ns in cols for n in ns]
    for n in nodes:
        n['explain'] = EXPLAIN[n['id']]
    ctx.update({
        'has_profile': True, 'cols': cols, 'logged': logged, 'pbf_note': m.pbf_note,
        'edges': [dict(src=a, dst=b, label=l, kind=k) for a, b, l, k in EDGES],
    })
    return render(request, 'tracker/metrics.html', ctx)
