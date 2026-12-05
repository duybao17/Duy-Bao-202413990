"""Recovery log tests (sleep, water, workouts). All hours, litres and minutes are
ILLUSTRATIVE test numbers, not recommendations; expected results are computed by
hand."""
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .forms_recovery import SleepForm, WaterForm, WorkoutForm
from .models import SleepLog, WaterLog, WorkoutSession
from .services import wellness as w

D = Decimal
MON = date(2026, 12, 7)  # a Monday
assert MON.weekday() == 0


def sl(night, nap='0'):
    return SimpleNamespace(night_hours=D(night), nap_hours=D(nap))


def wk(day, slot, sport, muscles=(), minutes=60):
    return SimpleNamespace(date=day, slot=slot, sport=sport, muscle_groups=list(muscles),
                           duration_minutes=minutes)


class WellnessServiceTests(SimpleTestCase):
    def test_sleep_range(self):
        w.check_sleep(D('0'), D('0'))
        w.check_sleep(D('16'), D('6'))
        for night, nap in ((D('16.1'), D('0')), (D('-0.1'), D('0')), (D('8'), D('6.1')), (D('8'), D('-1')),
                           (None, D('0'))):
            with self.assertRaises(ValueError):
                w.check_sleep(night, nap)

    def test_water_range(self):
        w.check_water(D('0'))
        w.check_water(D('10'))
        for v in (D('10.01'), D('-0.5'), None):
            with self.assertRaises(ValueError):
                w.check_water(v)

    def test_gym_requires_muscles(self):
        with self.assertRaises(ValueError):
            w.clean_muscles('gym', [])
        with self.assertRaises(ValueError):
            w.clean_muscles('gym', ['wings'])
        # de-duplicated and put in the fixed order
        self.assertEqual(w.clean_muscles('gym', ['triceps', 'chest', 'chest']), ['chest', 'triceps'])

    def test_other_sport_drops_muscles(self):
        self.assertEqual(w.clean_muscles('football', ['chest', 'back']), [])
        self.assertEqual(w.clean_muscles('swimming', None), [])

    def test_unknown_sport_slot_and_minutes(self):
        with self.assertRaises(ValueError):
            w.clean_muscles('yoga', [])
        with self.assertRaises(ValueError):
            w.check_workout('night', 'football', [], 60)
        for minutes in (4, 481, 0):
            with self.assertRaises(ValueError):
                w.check_workout('morning', 'football', [], minutes)
        self.assertEqual(w.check_workout('morning', 'football', [], 5), [])
        self.assertEqual(w.check_workout('morning', 'football', [], 480), [])

    def test_fixed_lists(self):
        self.assertEqual(len(w.SPORTS), 8)
        self.assertEqual(len(w.MUSCLES), 11)

    def test_describe(self):
        self.assertEqual(w.describe_workout('morning', 'gym', ['triceps', 'chest', 'shoulders'], 60),
                         'Sáng: Gym (ngực, vai, tay sau) 60 phút')
        self.assertEqual(w.describe_workout('evening', 'football', [], 90), 'Tối: Bóng đá 90 phút')

    def test_week_has_seven_days_and_rest(self):
        days = w.build_week(MON, {}, {}, [])
        self.assertEqual([d.day for d in days], [MON + timedelta(days=i) for i in range(7)])
        self.assertTrue(all(d.rest and not d.sleep_logged and not d.water_logged for d in days))
        s = w.summarize_week(days)
        self.assertEqual((s.training_days, s.sessions, s.total_minutes, s.sleep_days, s.water_days),
                         (0, 0, 0, 0, 0))
        self.assertIsNone(s.avg_night)
        self.assertIsNone(s.avg_sleep_total)
        self.assertIsNone(s.avg_water)
        self.assertEqual(s.muscle_sessions, [])

    def test_week_summary(self):
        tue, thu, sun = MON + timedelta(days=1), MON + timedelta(days=3), MON + timedelta(days=6)
        sleep = {tue: sl('7.0', '0.5'), thu: sl('8.0', '0')}          # 2 logged days
        water = {tue: SimpleNamespace(liters=D('2.0')), sun: SimpleNamespace(liters=D('1.5')),
                 thu: SimpleNamespace(liters=D('2.5'))}                # 3 logged days
        sessions = [
            wk(tue, 'evening', 'football', minutes=90),
            wk(tue, 'morning', 'gym', ['triceps', 'chest', 'shoulders'], 60),  # sorted before evening
            wk(sun, 'afternoon', 'gym', ['chest', 'back'], 45),
        ]
        days = w.build_week(MON, sleep, water, sessions)
        self.assertEqual([x.slot for x in days[1].workouts], ['morning', 'evening'])
        self.assertTrue(days[0].rest)  # Monday: no session -> rest
        s = w.summarize_week(days)
        self.assertEqual(s.training_days, 2)       # Tue, Sun
        self.assertEqual(s.sessions, 3)
        self.assertEqual(s.total_minutes, 195)     # 60 + 90 + 45
        self.assertEqual((s.sleep_days, s.water_days), (2, 3))
        # means divide by the logged days only: night (7+8)/2, nap (0.5+0)/2, total (7.5+8)/2
        self.assertEqual(s.avg_night, D('7.5'))
        self.assertEqual(s.avg_nap, D('0.3'))      # 0.25 rounds half up
        self.assertEqual(s.avg_sleep_total, D('7.8'))  # 7.75 rounds half up
        self.assertEqual(s.avg_water, D('2.00'))   # (2.0 + 2.5 + 1.5) / 3
        # sessions per muscle group, in the fixed order
        self.assertEqual(s.muscle_sessions,
                         [('chest', 'ngực', 2), ('back', 'lưng', 1), ('shoulders', 'vai', 1),
                          ('triceps', 'tay sau', 1)])
        self.assertEqual(days[1].sleep_total, D('7.5'))
        self.assertIsNone(days[0].sleep_total)

    def test_water_logged_zero_counts_as_a_logged_day(self):
        days = w.build_week(MON, {}, {MON: SimpleNamespace(liters=D('0')),
                                      MON + timedelta(days=1): SimpleNamespace(liters=D('3'))}, [])
        s = w.summarize_week(days)
        self.assertEqual(s.water_days, 2)
        self.assertEqual(s.avg_water, D('1.50'))


class ModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user('a')

    def test_unique_sleep_and_water_per_user_day(self):
        SleepLog.objects.create(user=self.user, date=MON, night_hours=D('7.5'))
        with self.assertRaises(IntegrityError), transaction.atomic():
            SleepLog.objects.create(user=self.user, date=MON, night_hours=D('6'))
        WaterLog.objects.create(user=self.user, date=MON, liters=D('2'))
        with self.assertRaises(IntegrityError), transaction.atomic():
            WaterLog.objects.create(user=self.user, date=MON, liters=D('1'))
        other = get_user_model().objects.create_user('b')
        SleepLog.objects.create(user=other, date=MON, night_hours=D('6'))  # other user: allowed

    def test_decimals_round_trip(self):
        s = SleepLog.objects.create(user=self.user, date=MON, night_hours=D('7.5'), nap_hours=D('0.5'))
        s.refresh_from_db()
        self.assertEqual((s.night_hours, s.nap_hours), (D('7.5'), D('0.5')))
        WaterLog.objects.create(user=self.user, date=MON, liters=D('2'))
        self.assertEqual(WaterLog.objects.get().liters, D('2.00'))

    def test_model_clean_ranges(self):
        with self.assertRaises(ValidationError):
            SleepLog(user=self.user, date=MON, night_hours=D('17'), nap_hours=D('0')).full_clean()
        with self.assertRaises(ValidationError):
            WaterLog(user=self.user, date=MON, liters=D('11')).full_clean()
        SleepLog(user=self.user, date=MON, night_hours=D('16'), nap_hours=D('6')).full_clean()

    def test_workout_clean(self):
        with self.assertRaises(ValidationError):
            WorkoutSession(user=self.user, date=MON, slot='morning', sport='gym',
                           muscle_groups=[], duration_minutes=60).full_clean()
        ok = WorkoutSession(user=self.user, date=MON, slot='morning', sport='football',
                            muscle_groups=['chest'], duration_minutes=60)
        ok.full_clean()
        self.assertEqual(ok.muscle_groups, [])  # not kept for a non-gym sport

    def test_several_sessions_per_day_and_json_round_trip(self):
        WorkoutSession.objects.create(user=self.user, date=MON, slot='morning', sport='gym',
                                      muscle_groups=['chest', 'triceps'], duration_minutes=60)
        WorkoutSession.objects.create(user=self.user, date=MON, slot='evening', sport='football',
                                      duration_minutes=90)
        got = list(WorkoutSession.objects.filter(user=self.user, date=MON))
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0].muscle_groups, ['chest', 'triceps'])
        self.assertEqual(got[1].muscle_groups, [])


class FormTests(SimpleTestCase):
    def sleep(self, **kw):
        return SleepForm({'date': '2026-12-07', 'night_hours': '7.5', 'nap_hours': '0', **kw})

    def test_sleep_form(self):
        self.assertTrue(self.sleep().is_valid())
        self.assertFalse(self.sleep(night_hours='16.5').is_valid())
        self.assertFalse(self.sleep(nap_hours='6.5').is_valid())
        self.assertFalse(self.sleep(night_hours='-1').is_valid())
        self.assertFalse(self.sleep(night_hours='7.55').is_valid())  # one decimal only
        self.assertFalse(self.sleep(night_hours='abc').is_valid())
        self.assertFalse(self.sleep(date='2026-13-40').is_valid())

    def test_water_form(self):
        ok = WaterForm({'date': '2026-12-07', 'liters': '2.25'})
        self.assertTrue(ok.is_valid())
        self.assertEqual(ok.cleaned_data['liters'], D('2.25'))
        self.assertFalse(WaterForm({'date': '2026-12-07', 'liters': '10.5'}).is_valid())
        self.assertFalse(WaterForm({'date': '2026-12-07', 'liters': '-1'}).is_valid())

    def workout(self, **kw):
        data = {'date': '2026-12-07', 'slot': 'morning', 'sport': 'gym', 'muscle_groups': ['chest', 'back'],
                'duration_minutes': '60', **kw}
        return WorkoutForm(data)

    def test_workout_form(self):
        f = self.workout()
        self.assertTrue(f.is_valid(), f.errors)
        self.assertEqual(f.cleaned_data['muscle_groups'], ['chest', 'back'])
        self.assertFalse(self.workout(muscle_groups=[]).is_valid())            # gym needs muscles
        self.assertFalse(self.workout(muscle_groups=['wings']).is_valid())
        self.assertFalse(self.workout(sport='yoga').is_valid())                # fixed list
        self.assertFalse(self.workout(slot='night').is_valid())
        self.assertFalse(self.workout(duration_minutes='4').is_valid())
        self.assertFalse(self.workout(duration_minutes='481').is_valid())
        self.assertTrue(self.workout(duration_minutes='480').is_valid())

    def test_other_sport_discards_muscles(self):
        f = self.workout(sport='running', muscle_groups=['chest'])
        self.assertTrue(f.is_valid(), f.errors)
        self.assertEqual(f.cleaned_data['muscle_groups'], [])


class ViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user('local')  # LocalUserMiddleware logs in this user
        cls.other = User.objects.create_user('other')

    def day(self, day=MON, mode='day'):
        return self.client.get(reverse('recovery'), {'date': day.isoformat(), 'mode': mode})

    def test_pages_200_empty(self):
        r = self.day()
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Giấc ngủ')
        self.assertContains(r, 'Nước uống')
        self.assertContains(r, 'Nghỉ')
        r = self.day(mode='week')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Nghỉ')
        self.assertContains(r, '0/7 ngày')

    def test_nav_has_recovery(self):
        self.assertContains(self.client.get(reverse('meal_day')), reverse('recovery'))

    def test_invalid_date_no_500(self):
        for raw in ('abc', '2026-13-45', '', '0000-00-00', '9999-12-31'):
            for mode in ('day', 'week', 'zzz'):
                r = self.client.get(reverse('recovery'), {'date': raw, 'mode': mode})
                self.assertEqual(r.status_code, 200, (raw, mode))

    def test_save_and_edit_sleep(self):
        url = reverse('recovery_sleep_save')
        r = self.client.post(url, {'date': MON.isoformat(), 'night_hours': '7.5', 'nap_hours': '0.5'})
        self.assertEqual(r.status_code, 302)
        r = self.client.post(url, {'date': MON.isoformat(), 'night_hours': '6.0', 'nap_hours': '0'})
        self.assertEqual(SleepLog.objects.filter(user=self.user).count(), 1)  # same day = edit
        self.assertEqual(SleepLog.objects.get().night_hours, D('6.0'))
        self.assertContains(self.day(), '6 giờ')

    def test_invalid_sleep_rerenders_with_error(self):
        r = self.client.post(reverse('recovery_sleep_save'),
                             {'date': MON.isoformat(), 'night_hours': '20', 'nap_hours': '0'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(SleepLog.objects.exists())
        r = self.client.post(reverse('recovery_sleep_save'), {'date': 'zzz', 'night_hours': '7'})
        self.assertEqual(r.status_code, 200)

    def test_delete_sleep_and_water(self):
        SleepLog.objects.create(user=self.user, date=MON, night_hours=D('7'))
        WaterLog.objects.create(user=self.user, date=MON, liters=D('2'))
        self.assertEqual(self.client.post(reverse('recovery_sleep_delete'), {'date': MON.isoformat()}).status_code, 302)
        self.assertEqual(self.client.post(reverse('recovery_water_delete'), {'date': MON.isoformat()}).status_code, 302)
        self.assertFalse(SleepLog.objects.exists() or WaterLog.objects.exists())
        # malformed date: redirect, nothing deleted, no 500
        self.assertEqual(self.client.post(reverse('recovery_sleep_delete'), {'date': 'x'}).status_code, 302)

    def test_delete_needs_post(self):
        self.assertEqual(self.client.get(reverse('recovery_sleep_delete')).status_code, 405)
        self.assertEqual(self.client.get(reverse('recovery_water_save')).status_code, 405)
        w1 = WorkoutSession.objects.create(user=self.user, date=MON, slot='morning', sport='running',
                                           duration_minutes=30)
        self.assertEqual(self.client.get(reverse('recovery_workout_delete', args=[w1.pk])).status_code, 405)
        self.assertTrue(WorkoutSession.objects.filter(pk=w1.pk).exists())

    def test_save_water(self):
        url = reverse('recovery_water_save')
        self.assertEqual(self.client.post(url, {'date': MON.isoformat(), 'liters': '2'}).status_code, 302)
        self.client.post(url, {'date': MON.isoformat(), 'liters': '2.5'})
        self.assertEqual(WaterLog.objects.get().liters, D('2.5'))
        self.assertEqual(self.client.post(url, {'date': MON.isoformat(), 'liters': '11'}).status_code, 200)
        self.assertEqual(WaterLog.objects.get().liters, D('2.5'))

    def test_workout_add_edit_delete(self):
        add = reverse('recovery_workout_add')
        r = self.client.post(add, {'date': MON.isoformat(), 'slot': 'morning', 'sport': 'gym',
                                   'muscle_groups': ['chest', 'shoulders', 'triceps'], 'duration_minutes': '60'})
        self.assertEqual(r.status_code, 302)
        self.client.post(add, {'date': MON.isoformat(), 'slot': 'evening', 'sport': 'football',
                               'muscle_groups': ['chest'], 'duration_minutes': '90'})
        gym, ball = WorkoutSession.objects.order_by('id')
        self.assertEqual(gym.muscle_groups, ['chest', 'shoulders', 'triceps'])
        self.assertEqual(ball.muscle_groups, [])
        page = self.day()
        self.assertContains(page, 'Sáng: Gym (ngực, vai, tay sau) 60 phút')
        self.assertContains(page, 'Tối: Bóng đá 90 phút')
        # gym without muscles -> back to the form with an error, nothing saved
        r = self.client.post(add, {'date': MON.isoformat(), 'slot': 'afternoon', 'sport': 'gym',
                                   'duration_minutes': '30'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(WorkoutSession.objects.count(), 2)
        # edit: gym -> swimming drops the muscles
        edit = reverse('recovery_workout_edit', args=[gym.pk])
        self.assertEqual(self.client.get(edit).status_code, 200)
        r = self.client.post(edit, {'date': MON.isoformat(), 'slot': 'afternoon', 'sport': 'swimming',
                                    'duration_minutes': '45'})
        self.assertEqual(r.status_code, 302)
        gym.refresh_from_db()
        self.assertEqual((gym.sport, gym.slot, gym.muscle_groups, gym.duration_minutes),
                         ('swimming', 'afternoon', [], 45))
        # invalid edit keeps the record
        self.assertEqual(self.client.post(edit, {'date': MON.isoformat(), 'slot': 'afternoon', 'sport': 'gym',
                                                 'duration_minutes': '45'}).status_code, 200)
        gym.refresh_from_db()
        self.assertEqual(gym.sport, 'swimming')
        # delete
        self.assertEqual(self.client.post(reverse('recovery_workout_delete', args=[ball.pk])).status_code, 302)
        self.assertEqual(WorkoutSession.objects.count(), 1)

    def test_week_page_content(self):
        tue = MON + timedelta(days=1)
        WorkoutSession.objects.create(user=self.user, date=tue, slot='morning', sport='gym',
                                      muscle_groups=['chest', 'triceps'], duration_minutes=60)
        SleepLog.objects.create(user=self.user, date=tue, night_hours=D('7.5'), nap_hours=D('0.5'))
        WaterLog.objects.create(user=self.user, date=tue, liters=D('2'))
        r = self.day(MON + timedelta(days=4), mode='week')  # any day of the week shows Mon..Sun
        self.assertContains(r, 'Sáng: Gym (ngực, tay sau) 60 phút')
        self.assertContains(r, '1/7 ngày')
        self.assertContains(r, f"{reverse('recovery')}?mode=day&amp;date={tue.isoformat()}")  # link to the day
        self.assertEqual(len(r.context['rows']), 7)
        self.assertEqual(r.context['rows'][0]['d'].day, MON)
        self.assertTrue(r.context['rows'][0]['d'].rest)

    def test_week_uses_constant_queries(self):
        for i in range(7):
            d = MON + timedelta(days=i)
            SleepLog.objects.create(user=self.user, date=d, night_hours=D('7'))
            WaterLog.objects.create(user=self.user, date=d, liters=D('2'))
            WorkoutSession.objects.create(user=self.user, date=d, slot='morning', sport='running',
                                          duration_minutes=30)
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as ctx:
            self.day(mode='week')
        mine = [q['sql'] for q in ctx if 'tracker_sleeplog' in q['sql'] or 'tracker_waterlog' in q['sql']
                or 'tracker_workoutsession' in q['sql']]
        self.assertEqual(len(mine), 3)  # one query per data type, not per day

    def test_user_isolation(self):
        SleepLog.objects.create(user=self.other, date=MON, night_hours=D('9'))
        WaterLog.objects.create(user=self.other, date=MON, liters=D('4'))
        theirs = WorkoutSession.objects.create(user=self.other, date=MON, slot='morning', sport='running',
                                               duration_minutes=40)
        for mode in ('day', 'week'):
            r = self.day(mode=mode)
            self.assertNotContains(r, 'Chạy bộ 40 phút')
            self.assertNotContains(r, '9 giờ')
        self.assertContains(self.day(mode='week'), '0/7 ngày')
        self.assertEqual(self.client.get(reverse('recovery_workout_edit', args=[theirs.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('recovery_workout_edit', args=[theirs.pk]), {
            'date': MON.isoformat(), 'slot': 'morning', 'sport': 'running', 'duration_minutes': '10'}).status_code, 404)
        self.assertEqual(self.client.post(reverse('recovery_workout_delete', args=[theirs.pk])).status_code, 404)
        self.assertTrue(WorkoutSession.objects.filter(pk=theirs.pk).exists())
        # deleting "my" sleep/water of that day must not touch the other user's rows
        self.client.post(reverse('recovery_sleep_delete'), {'date': MON.isoformat()})
        self.client.post(reverse('recovery_water_delete'), {'date': MON.isoformat()})
        self.assertTrue(SleepLog.objects.filter(user=self.other).exists())
        self.assertTrue(WaterLog.objects.filter(user=self.other).exists())
        # saving the same day as "me" creates my own row next to theirs
        self.client.post(reverse('recovery_sleep_save'), {'date': MON.isoformat(), 'night_hours': '7', 'nap_hours': '0'})
        self.assertEqual(SleepLog.objects.count(), 2)
        self.assertEqual(SleepLog.objects.get(user=self.other).night_hours, D('9'))
