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


# ---- M2: foods and import. Sample rows below are ILLUSTRATIVE, not USDA data. ----
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError

from .models import Food, FoodUnit

FOODS_CSV = (
    'fdc_id,ndb_number,description,category,state,kcal,protein_g,carb_g,fat_g,fiber_g,sugar_g,sodium_mg\n'
    '900001,1,Sample food A (illustrative),Group X,raw,100,10.5,20,5,,,\n'
    '900002,2,Sample food B (illustrative),Group Y,cooked,200,1,2.25,3,1.5,0.5,40\n'
)
UNITS_CSV = (
    'fdc_id,unit_name,grams_per_unit\n'
    '900001,cup,120.00\n'
    '900001,slice,30.50\n'
    '900002,piece,50.00\n'
    '999999,orphan,10.00\n'
)


class ImportFoodsTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        (d / 'foods.csv').write_text(FOODS_CSV, encoding='utf-8')
        (d / 'units.csv').write_text(UNITS_CSV, encoding='utf-8')
        self.args = {'foods': str(d / 'foods.csv'), 'units': str(d / 'units.csv')}

    def run_import(self):
        call_command('import_foods', stdout=open(Path(self.tmp.name) / 'out.txt', 'w'), **self.args)

    def test_imports_foods_and_units(self):
        self.run_import()
        self.assertEqual(Food.objects.count(), 2)
        a = Food.objects.get(external_id='900001')
        self.assertEqual((a.source, a.created_by), ('usda', None))
        self.assertEqual(a.kcal_100g, D('100'))
        self.assertEqual(a.protein_100g, D('10.5'))
        self.assertEqual(a.state, 'raw')
        self.assertEqual(FoodUnit.objects.filter(food=a).count(), 2)
        self.assertEqual(FoodUnit.objects.get(food=a, name='slice').grams, D('30.50'))

    def test_missing_optional_values_stay_empty_not_zero(self):
        self.run_import()
        a = Food.objects.get(external_id='900001')
        self.assertIsNone(a.fiber_100g)
        self.assertIsNone(a.sodium_mg_100g)
        self.assertEqual(Food.objects.get(external_id='900002').fiber_100g, D('1.5'))

    def test_orphan_unit_ignored(self):
        self.run_import()
        self.assertFalse(FoodUnit.objects.filter(name='orphan').exists())

    def test_rerun_does_not_duplicate(self):
        self.run_import()
        self.run_import()
        self.assertEqual(Food.objects.count(), 2)
        self.assertEqual(FoodUnit.objects.count(), 3)

    def test_missing_file_errors(self):
        with self.assertRaises(CommandError):
            call_command('import_foods', foods='nope.csv', units='nope2.csv')


class FoodViewTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.me, self.other = U.objects.create_user('me'), U.objects.create_user('other')
        self.client.force_login(self.me)
        base = dict(kcal_100g=D('100'), protein_100g=D('1'), carb_100g=D('1'), fat_100g=D('1'))
        self.shared = Food.objects.create(name='Shared apple (illustrative)', source='usda',
                                          external_id='1', category='Fruit', **base)
        self.mine = Food.objects.create(name='My own dish', created_by=self.me, **base)
        self.theirs = Food.objects.create(name='Their secret dish', created_by=self.other, **base)

    def test_list_shows_shared_and_own_only(self):
        names = [f.name for f in self.client.get(reverse('food_list')).context['page']]
        self.assertIn('Shared apple (illustrative)', names)
        self.assertIn('My own dish', names)
        self.assertNotIn('Their secret dish', names)

    def test_search(self):
        r = self.client.get(reverse('food_list'), {'q': 'apple'})
        self.assertEqual([f.name for f in r.context['page']], ['Shared apple (illustrative)'])

    def test_category_filter(self):
        r = self.client.get(reverse('food_list'), {'category': 'Fruit'})
        self.assertEqual(r.context['total'], 1)

    def test_detail_and_isolation(self):
        self.assertEqual(self.client.get(reverse('food_detail', args=[self.shared.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('food_detail', args=[self.mine.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('food_detail', args=[self.theirs.pk])).status_code, 404)

    def test_unique_source_external(self):
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            Food.objects.create(name='dup', source='usda', external_id='1',
                                kcal_100g=D('1'), protein_100g=D('1'), carb_100g=D('1'), fat_100g=D('1'))

