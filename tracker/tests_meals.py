"""Meal diary tests. All foods and numbers are ILLUSTRATIVE test data, not real
nutrition values; expected results below are computed by hand."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .models import BodyProfile, Food, FoodUnit, MealLog, MealLogItem
from .services import meals as m

D = Decimal


def fake_food(kcal='200', p='10', c='20', f='5', fiber=None, sugar=None, na=None):
    return SimpleNamespace(
        kcal_100g=D(kcal), protein_100g=D(p), carb_100g=D(c), fat_100g=D(f),
        fiber_100g=None if fiber is None else D(fiber),
        sugar_100g=None if sugar is None else D(sugar),
        sodium_mg_100g=None if na is None else D(na))


class MealServiceTests(SimpleTestCase):
    def test_grams_and_units(self):
        self.assertEqual(m.to_grams(D('150')), D('150'))
        self.assertEqual(m.to_grams(D('2'), D('50')), D('100'))  # 2 x 50 g
        self.assertEqual(m.to_grams(D('0.5'), D('120')), D('60.0'))

    def test_rejects_non_positive(self):
        with self.assertRaises(ValueError):
            m.to_grams(D('0'))
        with self.assertRaises(ValueError):
            m.to_grams(D('1'), D('0'))

    def test_line(self):
        # 150 g of a food with 200 kcal, P10, C20, F5 per 100 g -> x1.5
        n = m.line_nutrients(fake_food(), D('150'))
        self.assertEqual((n.kcal, n.protein, n.carb, n.fat), (D('300'), D('15'), D('30'), D('7.5')))
        self.assertIsInstance(n.kcal, Decimal)

    def test_optional_stays_none_not_zero(self):
        n = m.line_nutrients(fake_food(fiber='2'), D('50'))
        self.assertEqual(n.fiber, D('1'))
        self.assertIsNone(n.sugar)
        self.assertIsNone(n.sodium_mg)
        self.assertEqual(n.partial, frozenset({'sugar', 'sodium_mg'}))

    def test_meal_and_day_totals(self):
        a = m.line_nutrients(fake_food(), D('150'))             # 300 / 15 / 30 / 7.5
        b = m.line_nutrients(fake_food('100', '4', '10', '1'), D('200'))  # 200 / 8 / 20 / 2
        meal1 = m.sum_nutrients([a, b])
        self.assertEqual((meal1.kcal, meal1.protein, meal1.carb, meal1.fat),
                         (D('500'), D('23'), D('50'), D('9.5')))
        meal2 = m.sum_nutrients([a])
        day = m.sum_nutrients([meal1, meal2, m.sum_nutrients([])])
        self.assertEqual((day.kcal, day.fat), (D('800'), D('17.0')))

    def test_partial_optional_totals(self):
        a = m.line_nutrients(fake_food(fiber='2'), D('100'))    # fiber 2
        b = m.line_nutrients(fake_food(), D('100'))             # fiber unknown
        total = m.sum_nutrients([a, b])
        self.assertEqual(total.fiber, D('2'))                   # sum of known lines
        self.assertIn('fiber', total.partial)
        self.assertIsNone(total.sugar)
        self.assertNotIn('sugar', total.partial)                # nobody knows it: None, not "partial"
        day = m.sum_nutrients([total, m.sum_nutrients([a])])
        self.assertEqual(day.fiber, D('4'))
        self.assertIn('fiber', day.partial)

    def test_empty_sum_is_zero(self):
        n = m.sum_nutrients([])
        self.assertEqual(n.kcal, D('0'))
        self.assertIsNone(n.fiber)

    def test_scale_snapshot(self):
        item = SimpleNamespace(grams=D('100'), kcal=D('200'), protein=D('10'), carb=D('20'),
                               fat=D('5'), fiber=None, sugar=D('4'), sodium_mg=None)
        n = m.scale_snapshot(item, D('50'))
        self.assertEqual((n.kcal, n.sugar, n.fiber), (D('100'), D('2'), None))

    def test_percent(self):
        self.assertEqual(m.percent_of(D('1500'), D('2000')), 75)
        self.assertEqual(m.percent_of(D('2500'), D('2000')), 125)
        self.assertEqual(m.percent_of(D('1'), D('0')), 0)


PW = 'Xk9#mPq2vL'
PROFILE = {'sex': 'M', 'birth_date': date(2000, 1, 1), 'height_cm': D('175'),
           'weight_kg': D('70'), 'activity_level': 'moderate', 'goal': 'maintain'}


class MealViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user('local')  # same name the middleware uses
        self.other = User.objects.create_user('other', password=PW)
        self.food = Food.objects.create(
            source='manual', name='Test food', name_vi='Món thử', kcal_100g=D('200'),
            protein_100g=D('10'), carb_100g=D('20'), fat_100g=D('5'))
        self.cup = FoodUnit.objects.create(food=self.food, name='1 bát', grams=D('120'))
        self.day = date(2026, 3, 10)

    def add(self, food=None, **over):
        data = {'date': '2026-03-10', 'meal_type': 'lunch', 'unit': 'g', 'quantity': '150'}
        data.update(over)
        return self.client.post(reverse('meal_add_food', args=[(food or self.food).pk]), data)

    def test_add_in_grams_saves_snapshot(self):
        r = self.add()
        self.assertRedirects(r, reverse('meal_day') + '?date=2026-03-10')
        item = MealLogItem.objects.get()
        self.assertEqual(item.meal.user, self.user)
        self.assertEqual((item.grams, item.kcal, item.protein, item.carb, item.fat),
                         (D('150'), D('300'), D('15'), D('30'), D('7.5')))
        self.assertIsNone(item.fiber)
        self.assertEqual(item.food_name, 'Món thử')

    def test_add_in_units(self):
        self.add(unit=str(self.cup.pk), quantity='2')  # 2 x 120 g = 240 g -> x2.4
        item = MealLogItem.objects.get()
        self.assertEqual((item.grams, item.kcal, item.unit_name), (D('240'), D('480'), '1 bát'))

    def test_same_meal_reused(self):
        self.add()
        self.add(quantity='50')
        self.assertEqual(MealLog.objects.count(), 1)
        self.assertEqual(MealLogItem.objects.count(), 2)

    def test_unit_of_other_food_rejected(self):
        other_food = Food.objects.create(source='manual', name='x', kcal_100g=1, protein_100g=1,
                                         carb_100g=1, fat_100g=1)
        foreign = FoodUnit.objects.create(food=other_food, name='cup', grams=D('10'))
        self.add(unit=str(foreign.pk))
        self.assertEqual(MealLogItem.objects.count(), 0)

    def test_invalid_quantity_rejected(self):
        for q in ('0', '-5', 'abc', '99999'):
            self.add(quantity=q)
        self.assertEqual(MealLogItem.objects.count(), 0)

    def test_snapshot_survives_food_edit_and_delete(self):
        self.add()
        self.food.kcal_100g = D('999')
        self.food.save()
        self.assertEqual(MealLogItem.objects.get().kcal, D('300'))
        self.food.delete()
        item = MealLogItem.objects.get()
        self.assertIsNone(item.food)
        self.assertEqual((item.kcal, item.food_name), (D('300'), 'Món thử'))

    def test_edit_quantity_uses_current_food_values(self):
        self.add()
        item = MealLogItem.objects.get()
        r = self.client.post(reverse('meal_item_edit', args=[item.pk]), {'unit': 'g', 'quantity': '100'})
        self.assertEqual(r.status_code, 302)
        item.refresh_from_db()
        self.assertEqual((item.grams, item.kcal), (D('100'), D('200')))

    def test_edit_after_food_deleted_rescales_snapshot(self):
        self.add()
        self.food.delete()
        item = MealLogItem.objects.get()
        self.client.post(reverse('meal_item_edit', args=[item.pk]), {'unit': 'g', 'quantity': '75'})
        item.refresh_from_db()
        self.assertEqual((item.grams, item.kcal), (D('75'), D('150')))  # 300 x 75/150

    def test_delete_requires_post_and_removes_empty_meal(self):
        self.add()
        item = MealLogItem.objects.get()
        url = reverse('meal_item_delete', args=[item.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertEqual(MealLogItem.objects.count(), 0)
        self.assertEqual(MealLog.objects.count(), 0)

    def test_other_users_items_are_404(self):
        log = MealLog.objects.create(user=self.other, date=self.day, meal_type='lunch')
        item = MealLogItem.objects.create(
            meal=log, food=self.food, food_name='x', quantity=1, grams=100,
            kcal=1, protein=1, carb=1, fat=1)
        self.assertEqual(self.client.get(reverse('meal_item_edit', args=[item.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('meal_item_edit', args=[item.pk]),
                                          {'unit': 'g', 'quantity': '5'}).status_code, 404)
        self.assertEqual(self.client.post(reverse('meal_item_delete', args=[item.pk])).status_code, 404)
        self.assertEqual(MealLogItem.objects.count(), 1)

    def test_other_users_meals_not_shown(self):
        log = MealLog.objects.create(user=self.other, date=self.day, meal_type='lunch')
        MealLogItem.objects.create(meal=log, food=None, food_name='Secret dish', quantity=1,
                                   grams=100, kcal=1, protein=1, carb=1, fat=1)
        r = self.client.get(reverse('meal_day') + '?date=2026-03-10')
        self.assertNotContains(r, 'Secret dish')

    def test_cannot_add_other_users_food(self):
        private = Food.objects.create(created_by=self.other, source='manual', name='Private',
                                      kcal_100g=1, protein_100g=1, carb_100g=1, fat_100g=1)
        self.assertEqual(self.add(food=private).status_code, 404)
        self.assertEqual(self.client.get(reverse('meal_add_food', args=[private.pk])).status_code, 404)
        r = self.client.get(reverse('meal_add_search'), {'q': 'private'})
        self.assertNotContains(r, 'Private')

    def test_search_is_accent_insensitive(self):
        r = self.client.get(reverse('meal_add_search'), {'q': 'mon thu'})
        self.assertContains(r, 'Món thử')

    def test_unique_meal_per_day_and_type(self):
        MealLog.objects.create(user=self.user, date=self.day, meal_type='lunch')
        with self.assertRaises(IntegrityError), transaction.atomic():
            MealLog.objects.create(user=self.user, date=self.day, meal_type='lunch')

    def test_day_page_without_profile_invites_profile(self):
        self.add()
        r = self.client.get(reverse('meal_day') + '?date=2026-03-10')
        self.assertContains(r, 'Tạo hồ sơ')
        self.assertContains(r, '300,0')

    def test_day_page_with_profile_shows_targets(self):
        BodyProfile.objects.create(user=self.user, **PROFILE)
        self.add()
        r = self.client.get(reverse('meal_day') + '?date=2026-03-10')
        self.assertNotContains(r, 'Tạo hồ sơ')
        self.assertContains(r, 'Tổng cả ngày')
        self.assertContains(r, '300,0 /')

    def test_bad_date_falls_back_to_today(self):
        self.assertEqual(self.client.get(reverse('meal_day') + '?date=garbage').status_code, 200)
