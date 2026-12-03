"""Statistics tests. All foods and numbers are ILLUSTRATIVE test data, not real
nutrition values; expected results are computed by hand."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .models import BodyProfile, MealLog, MealLogItem
from .services import stats as s

D = Decimal


def tot(kcal, p, c, f):
    return SimpleNamespace(kcal=D(kcal), protein=D(p), carb=D(c), fat=D(f))


class StatsServiceTests(SimpleTestCase):
    def test_week_start_is_monday(self):
        self.assertEqual(s.week_start(date(2026, 3, 11)), date(2026, 3, 9))  # Wednesday
        self.assertEqual(s.week_start(date(2026, 3, 9)), date(2026, 3, 9))
        self.assertEqual(s.week_start(date(2026, 3, 15)), date(2026, 3, 9))  # Sunday

    def test_week_has_seven_days_and_marks_empty(self):
        week = s.build_week(date(2026, 3, 9), {date(2026, 3, 10): tot(2000, 100, 250, 60)})
        self.assertEqual(len(week), 7)
        self.assertEqual([d.logged for d in week], [False, True, False, False, False, False, False])
        self.assertEqual(week[0].kcal, D('0'))
        self.assertEqual(week[6].day, date(2026, 3, 15))

    def test_average_divides_by_logged_days_only(self):
        week = s.build_week(date(2026, 3, 9), {
            date(2026, 3, 9): tot(2000, 100, 250, 60),
            date(2026, 3, 11): tot(1000, 50, 100, 20)})
        a = s.average(week)  # (2000+1000)/2, not /7
        self.assertEqual((a.kcal, a.protein, a.carb, a.fat), (D('1500'), D('75'), D('175'), D('40')))

    def test_average_of_empty_week_is_none(self):
        self.assertIsNone(s.average(s.build_week(date(2026, 3, 9), {})))

    def test_logged_zero_day_counts_in_average(self):
        week = s.build_week(date(2026, 3, 9), {
            date(2026, 3, 9): tot(0, 0, 0, 0), date(2026, 3, 10): tot(1000, 0, 0, 0)})
        self.assertEqual(s.average(week).kcal, D('500'))

    def test_percent_of_targets(self):
        t = SimpleNamespace(kcal=D('2000'), protein_g=D('100'), carb_g=D('250'), fat_g=D('50'))
        day = s.DayStat(date(2026, 3, 9), D('1500'), D('120'), D('125'), D('25'), True)
        self.assertEqual(s.percents_of_targets(day, t), {'kcal': 75, 'protein': 120, 'carb': 50, 'fat': 50})

    def test_energy_shares(self):
        # P 50 g = 200 kcal, C 100 g = 400 kcal, F 40 g = 360 kcal; total 960
        r = s.energy_shares(D('50'), D('100'), D('40'))
        self.assertEqual(r, {'protein': D('20.8'), 'carb': D('41.7'), 'fat': D('37.5')})

    def test_energy_shares_zero(self):
        self.assertEqual(s.energy_shares(D('0'), D('0'), D('0')),
                         {'protein': D('0'), 'carb': D('0'), 'fat': D('0')})


PROFILE = {'sex': 'M', 'birth_date': date(2000, 1, 1), 'height_cm': D('175'),
           'weight_kg': D('70'), 'activity_level': 'moderate', 'goal': 'maintain'}


class StatsViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user('local')
        self.other = User.objects.create_user('other', password='Xk9#mPq2vL')

    def line(self, user, day, kcal, p, c, f, meal='lunch'):
        log, _ = MealLog.objects.get_or_create(user=user, date=day, meal_type=meal)
        return MealLogItem.objects.create(
            meal=log, food_name='Món thử', quantity=D('100'), unit_name='g', grams=D('100'),
            kcal=D(kcal), protein=D(p), carb=D(c), fat=D(f))

    def test_day_totals_sum_meals(self):
        self.line(self.user, date(2026, 3, 10), 300, 15, 30, 7.5)
        self.line(self.user, date(2026, 3, 10), 200, 10, 20, 5, meal='dinner')
        r = self.client.get(reverse('stats'), {'mode': 'day', 'date': '2026-03-10'})
        self.assertEqual(r.status_code, 200)
        st = r.context['stat']
        self.assertEqual((st.kcal, st.protein, st.carb, st.fat), (D('500'), D('25'), D('50'), D('12.5')))

    def test_week_view_and_average(self):
        self.line(self.user, date(2026, 3, 9), 2000, 100, 250, 60)
        self.line(self.user, date(2026, 3, 11), 1000, 50, 100, 20)
        self.line(self.user, date(2026, 3, 16), 9999, 1, 1, 1)  # next week, excluded
        r = self.client.get(reverse('stats'), {'mode': 'week', 'date': '2026-03-12'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['logged_days'], 2)
        self.assertEqual(r.context['avg'].kcal, D('1500'))
        self.assertEqual(r.context['start'], date(2026, 3, 9))
        self.assertContains(r, 'chưa ghi')

    def test_user_isolation(self):
        self.line(self.other, date(2026, 3, 10), 777, 10, 10, 10)
        r = self.client.get(reverse('stats'), {'mode': 'day', 'date': '2026-03-10'})
        self.assertFalse(r.context['stat'].logged)
        self.assertEqual(r.context['stat'].kcal, D('0'))
        r = self.client.get(reverse('stats'), {'mode': 'week', 'date': '2026-03-10'})
        self.assertEqual(r.context['logged_days'], 0)

    def test_with_profile_shows_percent(self):
        BodyProfile.objects.create(user=self.user, **PROFILE)
        self.line(self.user, date(2026, 3, 10), 300, 15, 30, 7.5)
        r = self.client.get(reverse('stats'), {'mode': 'day', 'date': '2026-03-10'})
        self.assertIsNotNone(r.context['pcts'])
        self.assertNotContains(r, 'Tạo hồ sơ')
        r = self.client.get(reverse('stats'), {'mode': 'week', 'date': '2026-03-10'})
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(r.context['avg_pcts'])

    def test_without_profile_invites_profile(self):
        self.line(self.user, date(2026, 3, 10), 300, 15, 30, 7.5)
        r = self.client.get(reverse('stats'), {'mode': 'day', 'date': '2026-03-10'})
        self.assertContains(r, 'Tạo hồ sơ')

    def test_bad_input_does_not_crash(self):
        for params in ({'date': 'abc'}, {'mode': 'zzz', 'date': '2026-13-45'}, {'mode': 'day', 'date': ''}, {}):
            self.assertEqual(self.client.get(reverse('stats'), params).status_code, 200, params)

    def test_week_uses_one_grouped_query(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        for i in range(9, 16):
            self.line(self.user, date(2026, 3, i), 100, 1, 1, 1)
        with CaptureQueriesContext(connection) as ctx:
            self.client.get(reverse('stats'), {'mode': 'week', 'date': '2026-03-10'})
        item_queries = [q for q in ctx.captured_queries if 'tracker_meallogitem' in q['sql']]
        self.assertEqual(len(item_queries), 1)
        self.assertIn('GROUP BY', item_queries[0]['sql'])
