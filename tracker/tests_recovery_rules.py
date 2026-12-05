"""Tests of the recovery rules (phase 2). Every body, food, sleep, water and workout
number here is ILLUSTRATIVE test data, not a recommendation; expected values are
computed by hand (70 kg man unless stated)."""
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .models import BodyProfile, MealLog, MealLogItem, SleepLog, WaterLog, WorkoutSession
from .services import recovery_rules as r
from .services.wellness import WellnessDay, WorkoutItem

D = Decimal
MON = date(2026, 12, 7)  # a Monday


def person(sex='M', weight='70', age=30, goal='maintain', bmr='1700', tdee='2600', kcal='2600'):
    return r.Person(sex, D(weight), age, goal, D(bmr), D(tdee), D(kcal))


def wo(sport='gym', minutes=60, muscles=('chest',), slot='morning'):
    return WorkoutItem(slot, sport, tuple(muscles) if sport == 'gym' else (), minutes)


def wd(day=MON, night=None, nap=None, water=None, *workouts):
    return WellnessDay(day, None if night is None else D(night), None if nap is None else D(nap),
                       None if water is None else D(water), tuple(workouts))


def tot(kcal='2600', protein='100', carb='300'):
    return SimpleNamespace(kcal=D(kcal), protein=D(protein), carb=D(carb))


def day_eval(p=None, day=None, prev=None, totals=None):
    return r.evaluate_day(p or person(), day or wd(), prev, totals)


class LoadTests(SimpleTestCase):
    def test_band_edges(self):
        cases = {0: 'Nghỉ', 1: 'Nhẹ', 44: 'Nhẹ', 45: 'Vừa', 89: 'Vừa', 90: 'Cao', 179: 'Cao', 180: 'Rất cao',
                 400: 'Rất cao'}
        for minutes, label in cases.items():
            self.assertEqual(r.load_level(minutes)[1], label, minutes)

    def test_minutes_are_summed_over_sessions(self):
        e = day_eval(day=wd(MON, None, None, None, wo(minutes=45), wo('football', 45, slot='evening')))
        self.assertEqual((e.load_label, e.minutes), ('Cao', 90))  # 45 + 45 = 90


def rowd(e, key):
    return next(x for x in e.rows if x.key == key)


class NutritionTests(SimpleTestCase):
    def test_protein_edges(self):  # 70 kg: 1.4 g/kg = 98 g, 2.0 g/kg = 140 g
        for protein, text, status in (('97.9', 'Thiếu 1 g', 'warn'), ('80', 'Thiếu 18 g', 'warn'),
                                      ('98', 'Đủ', 'ok'), ('140', 'Đủ', 'ok'),
                                      ('140.1', 'Vượt 1 g', 'warn'), ('150', 'Vượt 10 g', 'warn')):
            row = rowd(day_eval(totals=tot(protein=protein)), 'protein')
            self.assertEqual((row.text, row.status), (text, status), protein)
        self.assertEqual(rowd(day_eval(totals=tot(protein='95')), 'protein').value, D('3'))  # 98 - 95, no drift
        self.assertEqual(rowd(day_eval(person(weight='65'), totals=tot(protein='91')), 'protein').text, 'Đủ')  # 1.4*65

    def test_no_target_numbers_in_text(self):
        for key in ('protein', 'carb', 'kcal', 'water'):
            row = rowd(day_eval(day=wd(MON, None, None, '1', wo()), totals=tot(protein='50', carb='100', kcal='900')), key)
            self.assertNotIn('mục tiêu', row.text)
            self.assertNotIn('–', row.text)

    def test_carb_edges_per_load(self):
        # (minutes, carb low g, carb high g) for 70 kg: rest 3-5, moderate 5-7, high 6-10, very high 8-12 g/kg
        for minutes, lo, hi in ((0, 210, 350), (30, 210, 350), (60, 350, 490), (120, 420, 700), (200, 560, 840)):
            day = wd(MON, None, None, None, *([wo(minutes=minutes)] if minutes else []))
            low = rowd(day_eval(day=day, totals=tot(carb=str(lo - 1))), 'carb')
            self.assertEqual((low.text, low.value), ('Thiếu 1 g', D('1')), minutes)
            self.assertEqual(rowd(day_eval(day=day, totals=tot(carb=str(lo))), 'carb').text, 'Đủ', minutes)
            self.assertEqual(rowd(day_eval(day=day, totals=tot(carb=str(hi))), 'carb').text, 'Đủ', minutes)
            self.assertEqual(rowd(day_eval(day=day, totals=tot(carb=str(hi + 5))), 'carb').text, 'Vượt 5 g', minutes)

    def test_kcal_gap_and_bmr_note(self):  # target 2600: "close" = 2340..2860
        for kcal, text, status in (('2340', 'Gần đủ', 'ok'), ('2860', 'Gần đủ', 'ok'), ('2339', 'Thiếu 261 kcal', 'warn'),
                                   ('2861', 'Vượt 261 kcal', 'warn'), ('2000', 'Thiếu 600 kcal', 'warn')):
            row = rowd(day_eval(totals=tot(kcal=kcal)), 'kcal')
            self.assertEqual((row.text, row.status), (text, status), kcal)
        self.assertEqual(rowd(day_eval(totals=tot(kcal='3000')), 'kcal').text, 'Vượt 400 kcal')
        self.assertEqual(rowd(day_eval(totals=tot(kcal='1699.9')), 'kcal').note, 'Thấp hơn BMR.')
        self.assertEqual(rowd(day_eval(totals=tot(kcal='1700')), 'kcal').note, '')  # equal to BMR is not below
        self.assertEqual(rowd(day_eval(totals=tot(kcal='2600')), 'kcal').note, '')

    def test_no_meals_logged(self):
        e = day_eval()
        for key in ('protein', 'carb', 'kcal'):
            self.assertEqual((rowd(e, key).status, rowd(e, key).verdict), ('none', 'Chưa có dữ liệu'))

    def test_water_rest_day_by_sex(self):
        self.assertEqual(rowd(day_eval(day=wd(MON, None, None, '1.99')), 'water').text, 'Thiếu 0,1 L')
        self.assertEqual(rowd(day_eval(day=wd(MON, None, None, '2.0')), 'water').text, 'Đủ')
        f = person('F')
        self.assertEqual(rowd(day_eval(f, wd(MON, None, None, '1.59')), 'water').text, 'Thiếu 0,1 L')
        self.assertEqual(rowd(day_eval(f, wd(MON, None, None, '1.6')), 'water').text, 'Đủ')
        self.assertEqual(rowd(day_eval(f, wd(MON, None, None, '1.0')), 'water').text, 'Thiếu 0,6 L')

    def test_water_training_day(self):
        # man, 60 min: 2.0 + 0.4 = 2.4 L is the lower bound
        day = lambda w_: wd(MON, None, None, w_, wo(minutes=60))  # noqa: E731
        self.assertEqual(rowd(day_eval(day=day('2.39')), 'water').text, 'Thiếu 0,1 L')
        self.assertEqual(rowd(day_eval(day=day('2.0')), 'water').text, 'Thiếu 0,4 L')
        self.assertEqual(rowd(day_eval(day=day('2.4')), 'water').text, 'Đủ')
        # 90 min: 2.0 + 0.4 * 1.5 = 2.6
        self.assertEqual(rowd(day_eval(day=wd(MON, None, None, '2', wo(minutes=90))), 'water').text, 'Thiếu 0,6 L')

    def test_water_not_logged(self):
        self.assertEqual(rowd(day_eval(), 'water').verdict, 'Chưa có dữ liệu')


class RecoveryTests(SimpleTestCase):
    def test_sleep_and_tier_matrix(self):
        heavy = wo(minutes=120)   # load Cao
        light = wo('running', 30)
        cases = [('6.9', heavy, 'Thiếu 0,1 giờ', 'Ưu tiên nghỉ ngơi'), ('6.9', light, 'Thiếu 0,1 giờ', 'Cần chú ý'),
                 ('6.9', None, 'Thiếu 0,1 giờ', 'Cần chú ý'), ('7.0', heavy, 'Đủ', 'Đủ'), ('7.0', light, 'Đủ', 'Đủ')]
        for night, session, sleep_text, tier in cases:
            e = day_eval(day=wd(MON, night, None, None, *([session] if session else [])))
            self.assertEqual((rowd(e, 'sleep').text, rowd(e, 'tier').text), (sleep_text, tier), (night, session))
        very = day_eval(day=wd(MON, '6', None, None, wo(minutes=200)))
        self.assertEqual(rowd(very, 'tier').text, 'Ưu tiên nghỉ ngơi')
        self.assertEqual(rowd(very, 'sleep').text, 'Thiếu 1,0 giờ')

    def test_sleep_not_logged(self):
        e = day_eval()
        self.assertEqual((rowd(e, 'sleep').status, rowd(e, 'tier').status), ('none', 'none'))

    def test_nap_note(self):
        self.assertEqual(rowd(day_eval(day=wd(MON, '8', '0.4')), 'sleep').note, '')
        self.assertEqual(rowd(day_eval(day=wd(MON, '8', '0.5')), 'sleep').note, 'Ngủ trưa nên dưới 30 phút.')
        self.assertEqual(rowd(day_eval(day=wd(MON, None, '1')), 'sleep').note, 'Ngủ trưa nên dưới 30 phút.')

    def test_muscle_repeat_tip(self):
        prev = wd(MON - timedelta(days=1), None, None, None, wo(muscles=('chest', 'back', 'biceps')))
        today = wd(MON, None, None, None, wo(muscles=('triceps', 'chest', 'back'), slot='evening'))
        tip = 'Cân nhắc cho nghỉ nhóm cơ: ngực, lưng.'
        self.assertIn(tip, day_eval(day=today, prev=prev).tips)
        self.assertNotRegex(tip, r'\d')  # no rest hours are claimed
        # football the day before, a different group, or no previous day: no reminder
        for other in (wd(MON, None, None, None, wo('football', 60)), wd(MON, None, None, None, wo(muscles=('quads',))), None):
            self.assertFalse(any('nghỉ nhóm cơ' in t for t in day_eval(day=today, prev=other).tips))

    def test_post_workout_tip(self):
        one = day_eval(day=wd(MON, None, None, None, wo())).tips
        self.assertIn('Sau tập, ăn khoảng 18–28 g protein.', one)  # 70 * 0.25 = 17.5 -> 18; 70 * 0.4 = 28
        two = day_eval(day=wd(MON, None, None, None, wo(), wo('running', 30, slot='evening'))).tips
        self.assertIn('Sau tập, ăn khoảng 18–28 g protein. Giữa hai buổi, carb 70–84 g mỗi giờ.', two)
        self.assertFalse(any('Sau tập' in t for t in day_eval().tips))  # rest day


class TipsTests(SimpleTestCase):
    def test_priority_cap_and_headline(self):
        prev = wd(MON - timedelta(days=1), None, None, None, wo(muscles=('chest',)))
        day = wd(MON, '6.5', None, '2.0', wo(muscles=('chest',)))  # 60 min: moderate, water bound 2.4
        e = day_eval(day=day, prev=prev, totals=tot(protein='70', carb='300'))
        self.assertEqual(e.tips, (
            'Ngủ thêm khoảng 0,5 giờ.',                    # 7 - 6.5
            'Uống thêm khoảng 0,4 L nước.',                # 2.4 - 2.0
            'Bổ sung thêm khoảng 28 g protein.',           # 98 - 70
            'Bổ sung thêm khoảng 50 g carb.',              # 350 - 300 (moderate load)
            'Sau tập, ăn khoảng 18–28 g protein.',
        ))  # the muscle tip would be the 6th and is cut
        self.assertEqual((e.status, e.ok_count, e.total), ('warn', 1, 6))  # only kcal 2600 is fine
        self.assertEqual(e.headline, '5 mục cần chú ý.')

    def test_all_fine(self):
        e = day_eval(day=wd(MON, '8', None, '2.0'), totals=tot(protein='100', carb='300'))
        self.assertEqual(e.tips, ('Hôm nay các chỉ số đều ổn.',))
        self.assertEqual((e.status, e.ok_count, e.total, e.headline), ('ok', 6, 6, 'Hôm nay các chỉ số đều ổn.'))

    def test_no_data_is_not_fine(self):
        e = day_eval()
        self.assertEqual(e.tips, ('Chưa đủ dữ liệu để gợi ý.',))
        self.assertEqual((e.status, e.ok_count, e.total), ('none', 0, 6))


class AgeTests(SimpleTestCase):
    def test_edges(self):
        for age, expected in ((17, False), (18, True), (64, True), (65, False)):
            self.assertEqual(r.applies(age), expected)
            self.assertEqual(day_eval(person(age=age)).state, 'ok' if expected else 'age')
            self.assertEqual(r.evaluate_week(person(age=age), [wd(MON + timedelta(days=i)) for i in range(7)], {}).state,
                             'ok' if expected else 'age')

    def test_no_profile(self):
        self.assertEqual(r.evaluate_day(None, wd(), None, None).state, 'no_profile')
        self.assertEqual(r.evaluate_week(None, [], {}).state, 'no_profile')


def week(**by_index):
    """7 days from MON; by_index maps d0..d6 to a dict(w=[sessions], night=, water=)."""
    out = []
    for i in range(7):
        k = by_index.get(f'd{i}', {})
        out.append(wd(MON + timedelta(days=i), k.get('night'), None, k.get('water'), *k.get('w', ())))
    return out


def meals(**kw):  # d0=(kcal, protein)
    return {MON + timedelta(days=int(k[1:])): SimpleNamespace(kcal=D(v[0]), protein=D(v[1])) for k, v in kw.items()}


def row(ev, key):
    return next(x for x in ev.rows if x.key == key)


class WeekTests(SimpleTestCase):
    def sample(self):
        return week(
            d0=dict(w=[wo(muscles=('chest', 'back'))], night='7', water='2.0'),
            d2=dict(w=[wo(muscles=('chest', 'shoulders'))], night='6.9', water='1.5'),
            d4=dict(w=[wo('football', 150)]))

    def test_strength_days(self):
        ev = r.evaluate_week(person(), self.sample(), {})
        self.assertEqual((row(ev, 'strength').status, row(ev, 'strength').text), ('ok', 'Đủ'))
        one = r.evaluate_week(person(), week(d0=dict(w=[wo()])), {})
        self.assertEqual(row(one, 'strength').text, 'Thiếu 1 ngày')
        none = r.evaluate_week(person(), week(d4=dict(w=[wo('running', 30)])), {})
        self.assertEqual(row(none, 'strength').text, 'Thiếu 2 ngày')
        self.assertNotIn('muscles', [x.key for x in none.rows])  # no gym session: no muscle row

    def test_muscle_groups(self):
        m = row(r.evaluate_week(person(), self.sample(), {}), 'muscles')
        self.assertEqual((m.status, m.text), ('warn', '9 nhóm chưa đủ'))
        self.assertEqual(m.items[:3], ('Lưng: Thiếu 1 buổi', 'Vai: Thiếu 1 buổi', 'Tay trước: Thiếu 2 buổi'))
        joined = ' '.join(m.items)
        self.assertNotIn('Ngực', joined)       # chest has 2 sessions
        self.assertNotIn('Cẳng tay', joined)   # forearms are not a major group
        self.assertIn('Bụng: Thiếu 2 buổi', joined)

    def test_other_activity_minutes(self):
        ev = r.evaluate_week(person(), self.sample(), {})
        self.assertEqual((row(ev, 'other').status, row(ev, 'other').text), ('ok', 'Đủ'))  # gym is not counted
        less = r.evaluate_week(person(), week(d1=dict(w=[wo('running', 105)])), {})
        self.assertEqual(row(less, 'other').text, 'Thiếu 45 phút')
        self.assertEqual(row(r.evaluate_week(person(), week(d1=dict(w=[wo('running', 149)])), {}), 'other').text,
                         'Thiếu 1 phút')

    def test_averages_use_logged_days_only(self):
        ev = r.evaluate_week(person(), self.sample(), {})
        # sleep: (7 + 6.9) / 2 = 6.95, below 7 (not rounded up first); logged on 2 of 7 days
        self.assertEqual((row(ev, 'sleep').text, row(ev, 'sleep').meta), ('Thiếu 0,1 giờ', '2/7 ngày'))
        # water: (2.0 + 1.5) / 2 = 1.75: short by 0.25 -> 0,3 for a man; enough for a woman (1.6)
        self.assertEqual(row(ev, 'water').text, 'Thiếu 0,3 L')
        self.assertEqual(row(r.evaluate_week(person('F'), self.sample(), {}), 'water').text, 'Đủ')

    def test_nutrition(self):
        ev = r.evaluate_week(person(), self.sample(), meals(d0=('2600', '98'), d1=('2000', '70')))
        n = row(ev, 'nutrition')   # kcal mean 2300 vs target 2600: short 300
        self.assertEqual(n.items, ('Kcal: Thiếu 300 kcal', 'Protein: Thiếu 14 g'))  # protein mean 84 vs 98
        self.assertEqual((n.status, n.meta), ('warn', '2/7 ngày'))
        ok = row(r.evaluate_week(person(), self.sample(), meals(d0=('2860', '140'))), 'nutrition')
        self.assertEqual((ok.status, ok.text), ('ok', 'Đủ'))   # +10 % kcal and 2.0 g/kg are the edges

    def test_week_tips_and_headline(self):
        ev = r.evaluate_week(person(), self.sample(), meals(d0=('2600', '98'), d1=('2000', '70')))
        self.assertEqual(ev.tips[:4], ('Ngủ thêm khoảng 0,1 giờ mỗi đêm.', 'Uống thêm khoảng 0,3 L nước mỗi ngày.',
                                       'Bổ sung thêm khoảng 14 g protein mỗi ngày.', 'Ăn thêm khoảng 300 kcal mỗi ngày.'))
        self.assertEqual(ev.tips[4], 'Tập thêm cho: lưng, vai, tay trước và 6 nhóm khác.')
        self.assertEqual(len(ev.tips), 5)
        self.assertEqual((ev.status, ev.total, ev.ok_count), ('warn', 6, 2))  # strength and other are fine

    def test_missing_data(self):
        ev = r.evaluate_week(person(), week(d0=dict(w=[wo()])), {})
        for key in ('sleep', 'water', 'nutrition'):
            self.assertEqual(row(ev, key).status, 'none', key)
        empty = r.evaluate_week(person(), week(), {})
        self.assertTrue(empty.empty)
        self.assertEqual(empty.rows, ())

    def test_roadmap_lose(self):
        ev = r.evaluate_week(person(goal='lose'), self.sample(), meals(d0=('2300', '98'), d1=('2300', '126')))
        self.assertEqual(ev.goal_title, 'Giảm mỡ')
        rm = {x.key: x for x in ev.roadmap}
        self.assertEqual(len(ev.roadmap), 4)
        self.assertEqual(rm['r_strength'].status, 'ok')
        self.assertEqual((rm['r_protein'].status, rm['r_protein'].text), ('ok', 'Đủ'))  # (98 + 126) / 2 = 112 = 1.6 g/kg
        self.assertEqual(rm['r_deficit'].status, 'ok')     # 2600 - 2300 = 300 <= 500
        self.assertEqual(rm['r_pace'].status, 'none')
        big = {x.key: x for x in r.evaluate_week(person(goal='lose'), self.sample(), meals(d0=('2000', '98'))).roadmap}
        self.assertEqual((big['r_deficit'].status, big['r_deficit'].text), ('warn', 'Vượt 100 kcal'))  # 600 - 500
        self.assertEqual(big['r_protein'].text, 'Thiếu 14 g')

    def test_roadmap_maintain(self):
        ev = r.evaluate_week(person(), self.sample(), meals(d0=('2600', '98')))
        rm = {x.key: x for x in ev.roadmap}
        self.assertEqual(ev.goal_title, 'Giữ cân')
        self.assertEqual(rm['r_move'].status, 'ok')        # 2 gym days, 150 min outside
        self.assertEqual(rm['r_protein'].status, 'ok')     # 1.4 g/kg edge
        self.assertEqual((rm['r_kcal'].status, rm['r_kcal'].text), ('ok', 'Gần đủ'))
        weak = r.evaluate_week(person(), week(d0=dict(w=[wo()])), {})
        self.assertEqual({x.key: x for x in weak.roadmap}['r_move'].status, 'warn')

    def test_roadmap_gain(self):
        gain = lambda m: {x.key: x for x in r.evaluate_week(person(goal='gain'), self.sample(), meals(d0=m)).roadmap}  # noqa
        rm = gain(('2860', '112'))
        self.assertEqual(r.evaluate_week(person(goal='gain'), self.sample(), {}).goal_title, 'Tăng cơ')
        self.assertEqual(rm['r_protein'].status, 'ok')     # 1.6 g/kg edge
        self.assertEqual(rm['r_surplus'].status, 'ok')     # (2860 - 2600) = 260 = 10 % of 2600, edge
        self.assertEqual(rm['r_muscles'].status, 'warn')
        self.assertEqual(rm['r_sleep'].status, 'warn')
        self.assertEqual(gain(('2860', '155'))['r_protein'].text, 'Vượt 1 g')       # 155 - 154
        self.assertEqual(gain(('2600', '112'))['r_surplus'].text, 'Thiếu 260 kcal')  # 0 surplus
        self.assertEqual(gain(('3200', '112'))['r_surplus'].text, 'Vượt 80 kcal')    # 600 - 520


class FormatTests(SimpleTestCase):
    def test_num(self):
        self.assertEqual(r.num(D('1.40'), 2), '1,4')
        self.assertEqual(r.num(D('25.0'), 0), '25')
        self.assertEqual(r.num(D('17.5'), 0), '18')

    def test_one_decimal_rounds_up(self):
        self.assertEqual(r.fix1(D('1')), '1,0')
        self.assertEqual(r.fix1(D('0.25')), '0,3')
        self.assertEqual(r.fix1(D('0.6')), '0,6')


class ViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user('local')
        cls.other = User.objects.create_user('other')

    def profile(self, user=None, birth=date(1996, 1, 1), goal='maintain', sex='M'):
        return BodyProfile.objects.create(user=user or self.user, sex=sex, birth_date=birth, height_cm=D('175'),
                                          weight_kg=D('70'), activity_level='moderate', goal=goal)

    def meal(self, user, day, protein='100', carb='300', kcal='2600', kind='lunch'):
        log = MealLog.objects.create(user=user, date=day, meal_type=kind)
        MealLogItem.objects.create(meal=log, food_name='minh họa', quantity=1, grams=100, kcal=D(kcal),
                                   protein=D(protein), carb=D(carb), fat=D('50'))

    def get(self, mode='day', day=MON):
        return self.client.get(reverse('evaluation'), {'mode': mode, 'date': day.isoformat()})

    def fill(self, user=None):
        user = user or self.user
        SleepLog.objects.create(user=user, date=MON, night_hours=D('6.5'), nap_hours=D('0.5'))
        WaterLog.objects.create(user=user, date=MON, liters=D('2'))
        for d in (MON, MON - timedelta(days=1)):
            WorkoutSession.objects.create(user=user, date=d, slot='morning', sport='gym',
                                          muscle_groups=['chest'], duration_minutes=60)
        self.meal(user, MON, protein='70', carb='300', kcal='1500', kind='snack')

    def test_url_and_nav(self):
        self.assertEqual(reverse('evaluation'), '/evaluation/')
        self.assertContains(self.client.get(reverse('meal_day')), f'href="{reverse("evaluation")}"')

    def test_no_profile(self):
        for mode in ('day', 'week'):
            page = self.get(mode)
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, 'Tạo hồ sơ')

    def test_age_outside_range(self):
        self.profile(birth=date(2009, 12, 8))  # 16 on MON
        for mode in ('day', 'week'):
            self.assertContains(self.get(mode), 'Chưa áp dụng cho độ tuổi này.')
        BodyProfile.objects.update(birth_date=date(2008, 12, 7))  # exactly 18
        self.assertNotContains(self.get('day'), 'Chưa áp dụng cho độ tuổi này.')

    def test_day_no_data(self):
        self.profile()
        page = self.get('day')
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, '- Chưa đủ dữ liệu để gợi ý.')
        self.assertContains(page, 'Chưa có dữ liệu')
        self.assertContains(page, '0</span>/6')

    def test_day_full_data(self):
        self.profile()
        self.fill()
        page = self.get('day')
        self.assertEqual(page.status_code, 200)
        for text in ('Thiếu 0,5 giờ', 'Thiếu 0,4 L', 'Thiếu 28 g', 'Gợi ý hôm nay', 'Thấp hơn BMR.',
                     'Ngủ trưa nên dưới 30 phút.', 'Cần chú ý',
                     'Chỉ mang tính tham khảo, không phải lời khuyên y tế.'):
            self.assertContains(page, text)
        body = page.content.decode()
        self.assertEqual(body.count('Chỉ mang tính tham khảo'), 1)
        tips = [x for x in body.split('<div class="ev-tip">')[1:]]
        self.assertTrue(0 < len(tips) <= 5)
        self.assertTrue(all(t.startswith('- ') for t in tips))

    def test_all_fine_line(self):
        self.profile()
        SleepLog.objects.create(user=self.user, date=MON, night_hours=D('8'))
        WaterLog.objects.create(user=self.user, date=MON, liters=D('2'))
        self.meal(self.user, MON)
        page = self.get('day')
        self.assertContains(page, '<div class="ev-tip">- Hôm nay các chỉ số đều ổn.</div>', html=False)
        self.assertContains(page, '6</span>/6')

    def test_no_estimate_badge_targets_or_citations(self):
        self.profile()
        self.fill()
        for mode in ('day', 'week'):
            body = self.get(mode).content.decode()
            self.assertNotIn('ước lượng', body)
            page = body.split('class="ev-', 1)[1].split('</main>', 1)[0]
            for banned in ('WHO', 'ISSN', 'ACSM', 'doi', 'http', 'Nguồn', 'Thomas', '1,4', '2,0', 'g/kg'):
                self.assertNotIn(banned, page, (mode, banned))

    def test_week_pages_for_each_goal(self):
        SleepLog.objects.create(user=self.user, date=MON, night_hours=D('7'))
        WorkoutSession.objects.create(user=self.user, date=MON, slot='morning', sport='gym',
                                      muscle_groups=['chest', 'back'], duration_minutes=60)
        self.meal(self.user, MON)
        self.profile(goal='lose')
        for goal, title in (('lose', 'giảm mỡ'), ('maintain', 'giữ cân'), ('gain', 'tăng cơ')):
            BodyProfile.objects.update(goal=goal)
            page = self.get('week')
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, 'Gợi ý tuần này')
            self.assertContains(page, f'Lộ trình theo mục tiêu: {title}')
        page = self.get('week')
        self.assertContains(page, 'Thiếu 1 ngày')
        self.assertContains(page, 'Lưng: Thiếu 1 buổi')
        self.assertContains(page, 'Chỉ mang tính tham khảo')

    def test_week_empty(self):
        self.profile()
        self.assertContains(self.get('week'), 'Chưa có dữ liệu tuần này.')

    def test_invalid_dates_no_500(self):
        self.profile()
        for raw in ('abc', '2026-13-45', '', '0000-00-00', '9999-12-31', '1900-01-01'):
            for mode in ('day', 'week', 'zzz'):
                self.assertEqual(self.client.get(reverse('evaluation'), {'date': raw, 'mode': mode}).status_code, 200,
                                 (raw, mode))

    def test_recovery_pages_no_longer_hold_the_evaluation(self):
        self.profile()
        self.fill()
        for mode in ('day', 'week'):
            page = self.client.get(reverse('recovery'), {'mode': mode, 'date': MON.isoformat()})
            self.assertEqual(page.status_code, 200)
            for gone in ('Gợi ý hôm nay', 'Gợi ý tuần này', 'tiêu chí đạt', 'Chỉ mang tính tham khảo'):
                self.assertNotContains(page, gone)
            self.assertContains(page, 'Xem đánh giá')
            self.assertContains(page, f'{reverse("evaluation")}?mode={mode}')

    def test_user_isolation(self):
        self.profile(self.other)  # only the other user has a profile
        self.meal(self.other, MON, protein='300')
        self.assertContains(self.get('day'), 'Tạo hồ sơ')
        self.profile()
        page = self.get('day')
        self.assertContains(page, 'Chưa đủ dữ liệu để gợi ý.')  # the other user's meal is not counted
        self.assertNotContains(page, 'Vượt')
        self.fill(self.other)
        self.assertContains(self.get('week'), 'Chưa có dữ liệu tuần này.')
        self.assertContains(self.get('day'), 'Chưa đủ dữ liệu để gợi ý.')

    def test_week_queries_stay_constant(self):
        self.profile()
        for i in range(7):
            d = MON + timedelta(days=i)
            SleepLog.objects.create(user=self.user, date=d, night_hours=D('7'))
            WaterLog.objects.create(user=self.user, date=d, liters=D('2'))
            WorkoutSession.objects.create(user=self.user, date=d, slot='morning', sport='running', duration_minutes=30)
            self.meal(self.user, d)
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as ctx:
            self.assertEqual(self.get('week').status_code, 200)
        mine = [q for q in ctx if 'tracker_sleeplog' in q['sql'] or 'tracker_waterlog' in q['sql']
                or 'tracker_workoutsession' in q['sql'] or 'tracker_meallogitem' in q['sql']]
        self.assertEqual(len(mine), 4)
