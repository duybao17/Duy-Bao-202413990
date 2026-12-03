"""Body metric tests. All inputs are ILLUSTRATIVE numbers, not real people.
Expected values are computed by hand (see comments)."""
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .models import BodyProfile
from .services import body

D = Decimal


class BodyServiceTests(SimpleTestCase):
    def test_bmi(self):
        # 72 kg, 180 cm: 72 / 1.8^2 = 72 / 3.24 = 22.2222...
        self.assertAlmostEqual(body.calc_bmi(D('72'), D('180')), D('22.2222'), places=3)
        # 64 kg, 160 cm: 64 / 2.56 = 25 exactly
        self.assertEqual(body.calc_bmi(D('64'), D('160')), D('25'))

    def test_bmi_rejects_non_positive(self):
        with self.assertRaises(ValueError):
            body.calc_bmi(D('0'), D('170'))
        with self.assertRaises(ValueError):
            body.calc_bmi(D('60'), D('0'))

    def test_category_boundaries(self):
        c = body.bmi_category
        self.assertEqual(c(D('18.49')), 'Thiếu cân')
        self.assertEqual(c(D('18.5')), 'Bình thường')
        self.assertEqual(c(D('24.99')), 'Bình thường')
        self.assertEqual(c(D('25')), 'Thừa cân')
        self.assertEqual(c(D('29.99')), 'Thừa cân')
        self.assertEqual(c(D('30')), 'Béo phì')

    def test_cunbae_male(self):
        # Hand calc, man 30 y, BMI 25 (s = 0):
        # -44.988 + 15.09 + 79.3 - 16.25 - 15 + 3.9375 = 22.0895
        pbf = body.estimate_pbf('M', 30, D('25'))
        self.assertAlmostEqual(pbf, D('22.0895'), places=3)
        # independent re-computation with plain floats
        a, b = 30, 25
        expect = (-44.988 + 0.503 * a + 3.172 * b - 0.026 * b * b
                  - 0.02 * b * a + 0.00021 * b * b * a)
        self.assertAlmostEqual(float(pbf), expect, places=3)

    def test_cunbae_female(self):
        # Hand calc, woman 30 y, BMI 25 (s = 1): male value 22.0895
        # + 10.689 + 0.181*25 - 0.005*625 = + 10.689 + 4.525 - 3.125 = +12.089
        # => 34.1785
        pbf = body.estimate_pbf('F', 30, D('25'))
        self.assertAlmostEqual(pbf, D('34.1785'), places=3)
        a, b, s = 30, 25, 1
        expect = (-44.988 + 0.503 * a + 10.689 * s + 3.172 * b - 0.026 * b * b
                  + 0.181 * b * s - 0.02 * b * a - 0.005 * b * b * s + 0.00021 * b * b * a)
        self.assertAlmostEqual(float(pbf), expect, places=3)

    def test_sex_code_mapping(self):
        # 'M' must use s = 0 and 'F' s = 1 (BodyProfile codes are the reverse of the paper's 0/1 only by letter)
        m, f = body.estimate_pbf('M', 40, D('22')), body.estimate_pbf('F', 40, D('22'))
        self.assertGreater(f, m)
        self.assertNotEqual(m, f)

    def test_age_range(self):
        self.assertIsNone(body.estimate_pbf('M', 17, D('22')))
        self.assertIsNone(body.estimate_pbf('F', 81, D('22')))
        self.assertIsNotNone(body.estimate_pbf('M', 18, D('22')))
        self.assertIsNotNone(body.estimate_pbf('F', 80, D('22')))

    def test_result_outside_zero_hundred_is_none(self):
        # very low BMI for a young man gives a non-positive estimate: -44.988 + 0.503*18 + 3.172*5
        # - 0.026*25 - 0.02*5*18 + 0.00021*25*18 = about -39.1
        self.assertIsNone(body.estimate_pbf('M', 18, D('5')))

    def test_bfm_lbm_sum_to_weight(self):
        w = D('72')
        bfm = body.calc_bfm(w, D('25'))  # 72 * 25 / 100 = 18
        self.assertEqual(bfm, D('18'))
        self.assertEqual(body.calc_lbm(w, bfm), D('54'))
        self.assertEqual(bfm + body.calc_lbm(w, bfm), w)

    def test_body_metrics_bundle(self):
        # woman 30 y, 64 kg, 160 cm: BMI 25, PBF 34.1785 -> BFM 64*0.341785 = 21.874, LBM 42.126
        m = body.body_metrics('F', 30, D('64'), D('160'))
        self.assertEqual(m.bmi, D('25.0'))
        self.assertEqual(m.bmi_category, 'Thừa cân')
        self.assertEqual(m.pbf, D('34.2'))
        self.assertEqual(m.bfm, D('21.9'))
        self.assertEqual(m.lbm, D('42.1'))
        self.assertEqual(m.bfm_pct + m.lbm_pct, D('100.0'))
        self.assertEqual(m.pbf_note, '')

    def test_body_metrics_out_of_age(self):
        m = body.body_metrics('M', 16, D('60'), D('170'))
        self.assertIsNone(m.pbf)
        self.assertIsNone(m.bfm)
        self.assertIsNone(m.lbm)
        self.assertTrue(m.pbf_note)
        self.assertEqual(m.bmi_category, 'Bình thường')  # 60 / 2.89 = 20.76


class BodyViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('b')
        self.client.force_login(self.user)

    def make_profile(self, user, **kw):
        data = dict(sex='F', birth_date=date(1996, 1, 1), height_cm=D('160'), weight_kg=D('64'),
                    activity_level='light', goal='maintain')
        data.update(kw)
        return BodyProfile.objects.create(user=user, **data)

    def test_metrics_without_profile_invites_profile(self):
        r = self.client.get(reverse('metrics'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, reverse('profile'))

    def test_metrics_with_profile(self):
        self.make_profile(self.user)
        r = self.client.get(reverse('metrics') + '?date=2026-03-10')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'BMI')
        self.assertContains(r, 'chưa ghi bữa ăn')
        self.assertContains(r, 'tham khảo')

    def test_metrics_uses_only_own_profile(self):
        other = get_user_model().objects.create_user('c')
        self.make_profile(other, weight_kg=D('99'))
        self.assertContains(self.client.get(reverse('metrics')), reverse('profile'))

    def test_dashboard_and_stats_show_metrics(self):
        self.make_profile(self.user)
        self.assertContains(self.client.get(reverse('dashboard')), 'Chỉ số cơ thể')
        self.assertContains(self.client.get(reverse('stats')), 'Chỉ số cơ thể hiện tại')
