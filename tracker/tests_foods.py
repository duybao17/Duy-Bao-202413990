"""Tests for user-created foods. All numbers are ILLUSTRATIVE sample values, not real
nutrition data."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Food, FoodUnit

D = Decimal


def payload(**over):
    data = {
        'name_vi': 'Món thử nghiệm', 'state': 'other', 'category_choice': '', 'category_new': '',
        'kcal_100g': '30', 'protein_100g': '3', 'carb_100g': '4', 'fat_100g': '0.5',
        'fiber_100g': '', 'sugar_100g': '', 'sodium_mg_100g': '',
        'units-TOTAL_FORMS': '2', 'units-INITIAL_FORMS': '0',
        'units-MIN_NUM_FORMS': '0', 'units-MAX_NUM_FORMS': '1000',
        'units-0-name': '1 bó', 'units-0-grams': '200',
        'units-1-name': '', 'units-1-grams': '',
    }
    data.update(over)
    return data


class FoodCrudTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.me, self.other = U.objects.create_user('me'), U.objects.create_user('other')
        self.client.force_login(self.me)
        base = dict(kcal_100g=D('100'), protein_100g=D('1'), carb_100g=D('1'), fat_100g=D('1'))
        self.shared = Food.objects.create(name='Shared item (illustrative)', source='usda',
                                          external_id='1', category='Fruit', **base)
        self.theirs = Food.objects.create(name='Their dish', created_by=self.other, **base)

    def create(self, **over):
        return self.client.post(reverse('food_create'), payload(**over))

    def test_create_ok(self):
        r = self.create(category_new='Rau xanh', fiber_100g='2.1')
        food = Food.objects.get(name_vi='Món thử nghiệm')
        self.assertRedirects(r, reverse('food_detail', args=[food.pk]))
        self.assertEqual((food.source, food.created_by, food.name), ('manual', self.me, 'Món thử nghiệm'))
        self.assertEqual(food.category, 'Rau xanh')
        self.assertEqual(food.kcal_100g, D('30'))
        self.assertEqual(food.fiber_100g, D('2.1'))
        self.assertIsNone(food.sugar_100g)       # left empty, not 0
        self.assertIsNone(food.sodium_mg_100g)
        self.assertEqual([(u.name, u.grams) for u in food.units.all()], [('1 bó', D('200'))])

    def test_create_with_existing_category(self):
        self.create(category_choice='Fruit')
        self.assertEqual(Food.objects.get(name_vi='Món thử nghiệm').category, 'Fruit')

    def test_accent_free_search_finds_new_food(self):
        self.create(name_vi='Rau muống luộc')
        r = self.client.get(reverse('food_list'), {'q': 'rau muong'})
        self.assertEqual([f.name_vi for f in r.context['page']], ['Rau muống luộc'])

    def test_invalid_rejected(self):
        for bad in (
            {'name_vi': '   '}, {'kcal_100g': '-1'}, {'protein_100g': '-0.5'},
            {'kcal_100g': '1000'}, {'kcal_100g': ''}, {'fiber_100g': '-2'},
            {'protein_100g': '60', 'carb_100g': '30', 'fat_100g': '20'},
            {'units-0-grams': '0'}, {'units-0-grams': '-5'},
            {'units-1-name': '1 bó', 'units-1-grams': '50'},   # duplicate unit name
        ):
            r = self.create(**bad)
            self.assertEqual(r.status_code, 200, bad)
        self.assertFalse(Food.objects.filter(created_by=self.me).exists())

    def test_failed_save_creates_nothing_partial(self):
        self.create(**{'units-0-grams': '0'})
        self.assertFalse(FoodUnit.objects.filter(name='1 bó').exists())

    def test_edit_own_food(self):
        self.create()
        food = Food.objects.get(name_vi='Món thử nghiệm')
        unit = food.units.get()
        data = payload(name_vi='Món đã sửa', kcal_100g='45',
                       **{'units-INITIAL_FORMS': '1', 'units-0-id': unit.pk,
                          'units-0-food': food.pk, 'units-0-grams': '250'})
        self.client.post(reverse('food_edit', args=[food.pk]), data)
        food.refresh_from_db()
        self.assertEqual((food.name_vi, food.name, food.kcal_100g), ('Món đã sửa', 'Món đã sửa', D('45')))
        self.assertEqual(food.units.get().grams, D('250'))
        # search key follows the new name
        r = self.client.get(reverse('food_list'), {'q': 'da sua'})
        self.assertEqual(r.context['total'], 1)

    def test_cannot_edit_or_delete_shared_or_others(self):
        for food in (self.shared, self.theirs):
            for name in ('food_edit', 'food_delete'):
                url = reverse(name, args=[food.pk])
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, payload()).status_code, 404)
        self.assertTrue(Food.objects.filter(pk=self.theirs.pk).exists())

    def test_delete_needs_post_confirmation(self):
        self.create()
        food = Food.objects.get(name_vi='Món thử nghiệm')
        url = reverse('food_delete', args=[food.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertTrue(Food.objects.filter(pk=food.pk).exists())
        self.assertRedirects(self.client.post(url), reverse('food_list'))
        self.assertFalse(Food.objects.filter(pk=food.pk).exists())
        self.assertFalse(FoodUnit.objects.filter(food_id=food.pk).exists())

    def test_mine_filter_and_badge(self):
        self.create()
        r = self.client.get(reverse('food_list'), {'mine': '1'})
        self.assertEqual([f.name_vi for f in r.context['page']], ['Món thử nghiệm'])
        self.assertContains(r, 'Tự tạo')
        self.assertEqual(self.client.get(reverse('food_list')).context['total'], 2)

    def test_detail_buttons_only_for_own_foods(self):
        self.create()
        food = Food.objects.get(name_vi='Món thử nghiệm')
        self.assertContains(self.client.get(reverse('food_detail', args=[food.pk])),
                            reverse('food_edit', args=[food.pk]))
        self.assertNotContains(self.client.get(reverse('food_detail', args=[self.shared.pk])),
                               reverse('food_edit', args=[self.shared.pk]))
