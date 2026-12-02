"""Unit tests. Sample inputs are illustrative, not real people or foods."""
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .models import BodyProfile
from .services import nutrition as n

D = Decimal
PW = 'Xk9#mPq2vL'


class CalcTests(SimpleTestCase):
    def test_age_before_and_after_birthday(self):
        self.assertEqual(n.age_on(date(2000, 6, 15), date(2026, 6, 14)), 25)
        self.assertEqual(n.age_on(date(2000, 6, 15), date(2026, 6, 15)), 26)

    def test_bmr_male(self):
        # 10*70 + 6.25*175 - 5*30 + 5 = 1648.75
        self.assertEqual(n.calc_bmr('M', D('70'), D('175'), 30), D('1648.75'))

    def test_bmr_female(self):
        # 10*60 + 6.25*165 - 5*25 - 161 = 1345.25
        self.assertEqual(n.calc_bmr('F', D('60'), D('165'), 25), D('1345.25'))

    def test_tdee(self):
        self.assertEqual(n.calc_tdee(D('1600'), 'moderate'), D('2480.00'))

    def test_targets_maintain(self):
        t = n.calc_targets('M', D('70'), D('175'), 30, 'moderate', 'maintain')
        self.assertEqual(t.kcal, t.tdee)
        self.assertEqual(t.protein_g, D('112.0'))  # 1.6 * 70
        self.assertEqual(t.fat_g, t.kcal * D('0.25') / 9)
        total = 4 * t.protein_g + 9 * t.fat_g + 4 * t.carb_g
        self.assertEqual(total.quantize(D('0.0001')), t.kcal.quantize(D('0.0001')))

    def test_lose_and_gain_adjustment(self):
        base = n.calc_targets('M', D('70'), D('175'), 30, 'moderate', 'maintain')
        lose = n.calc_targets('M', D('70'), D('175'), 30, 'moderate', 'lose')
        gain = n.calc_targets('M', D('70'), D('175'), 30, 'moderate', 'gain')
        self.assertEqual(lose.kcal, base.tdee - 500)
        self.assertEqual(gain.kcal, base.tdee + 300)

    def test_kcal_never_below_bmr(self):
        t = n.calc_targets('F', D('50'), D('155'), 25, 'sedentary', 'lose')
        self.assertLess(t.tdee - 500, t.bmr)
        self.assertEqual(t.kcal, t.bmr)

    def test_returns_decimal(self):
        t = n.calc_targets('M', D('70'), D('175'), 30, 'light', 'maintain')
        for v in (t.bmr, t.tdee, t.kcal, t.protein_g, t.fat_g, t.carb_g):
            self.assertIsInstance(v, Decimal)


class ViewTests(TestCase):
    PROFILE = {
        'sex': 'M', 'birth_date': '2000-01-01', 'height_cm': '175',
        'weight_kg': '70', 'activity_level': 'moderate', 'goal': 'maintain',
    }

    def make_user(self, name='a'):
        return get_user_model().objects.create_user(name, password=PW)

    def test_no_login_goes_straight_to_profile_form(self):
        r = self.client.get(reverse('dashboard'))
        self.assertRedirects(r, reverse('profile'))
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)

    def test_anonymous_visitor_becomes_local_user(self):
        self.client.post(reverse('profile'), self.PROFILE)
        profile = BodyProfile.objects.get()
        self.assertEqual(profile.user.username, 'local')
        self.assertEqual(get_user_model().objects.filter(username='local').count(), 1)

    def test_profile_create_then_dashboard(self):
        self.client.post(reverse('profile'), self.PROFILE)
        self.assertEqual(BodyProfile.objects.count(), 1)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_profile_update_does_not_duplicate(self):
        self.client.post(reverse('profile'), self.PROFILE)
        self.client.post(reverse('profile'), {**self.PROFILE, 'weight_kg': '72'})
        self.assertEqual(BodyProfile.objects.get().weight_kg, D('72'))

    def test_users_cannot_see_each_other(self):
        a, b = self.make_user('a'), self.make_user('b')
        self.client.force_login(a)
        self.client.post(reverse('profile'), {**self.PROFILE, 'weight_kg': '99'})
        self.client.force_login(b)
        self.assertRedirects(self.client.get(reverse('dashboard')), reverse('profile'))
        self.assertIsNone(self.client.get(reverse('profile')).context['form'].instance.pk)

    def test_invalid_height_rejected(self):
        r = self.client.post(reverse('profile'), {**self.PROFILE, 'height_cm': '50'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(BodyProfile.objects.exists())
