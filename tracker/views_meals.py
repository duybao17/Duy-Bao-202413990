"""Meal diary (F5). Every query is scoped to request.user."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms_meals import MealItemForm
from .models import BodyProfile, MealLog, MealLogItem
from .services import meals, nutrition, text
from .views import visible_foods


def parse_day(raw) -> date:
    try:
        return datetime.strptime(raw or '', '%Y-%m-%d').date()
    except ValueError:
        return date.today()


def day_url(name, day, **extra):
    from urllib.parse import urlencode
    return f"{reverse(name)}?{urlencode({'date': day.isoformat(), **extra})}"


def day_summary(user, day):
    """Meals of one day with line and total nutrients (used by the diary page and
    reusable for statistics). Returns (list of meal dicts, day Nutrients)."""
    logs = {m.meal_type: m for m in
            MealLog.objects.filter(user=user, date=day).prefetch_related('items')}
    rows = []
    for key, label in MealLog.MEAL_TYPES:
        log = logs.get(key)
        items = list(log.items.all()) if log else []
        lines = [(i, meals.item_nutrients(i)) for i in items]
        rows.append({'key': key, 'label': label, 'lines': lines,
                     'total': meals.sum_nutrients(n for _, n in lines)})
    return rows, meals.sum_nutrients(r['total'] for r in rows)


def _targets(user, day):
    body = BodyProfile.objects.filter(user=user).first()
    if body is None:
        return None
    age = nutrition.age_on(body.birth_date, day)
    return nutrition.calc_targets(
        body.sex, body.weight_kg, body.height_cm, age, body.activity_level, body.goal)


def meal_day(request):
    day = parse_day(request.GET.get('date'))
    rows, total = day_summary(request.user, day)
    t = _targets(request.user, date.today())
    bars = []
    if t:
        for label, cls, value, target in (
            ('Kcal', 'bg-orange', total.kcal, t.kcal), ('Protein', 'bg-protein', total.protein, t.protein_g),
            ('Carb', 'bg-carb', total.carb, t.carb_g), ('Fat', 'bg-fat', total.fat, t.fat_g),
        ):
            pct = meals.percent_of(value, target)
            bars.append({'label': label, 'cls': cls, 'value': nutrition.round1(value),
                         'target': nutrition.round1(target), 'pct': pct, 'bar': min(pct, 100),
                         'over': pct > 100})
    return render(request, 'tracker/meal_day.html', {
        'day': day, 'prev_day': day - timedelta(days=1), 'next_day': day + timedelta(days=1),
        'is_today': day == date.today(), 'rows': rows, 'total': total, 'has_profile': t is not None,
        'bars': bars,
    })


def search_foods(user, q):
    """Foods the user may see that match q (accent-insensitive); same building
    blocks as the food list."""
    qs = visible_foods(user)
    for word in text.search_words(q):
        qs = qs.filter(search_key__contains=text.needle(word))
    return qs


def meal_add_search(request):
    day = parse_day(request.GET.get('date'))
    meal = request.GET.get('meal', '')
    if meal not in dict(MealLog.MEAL_TYPES):
        meal = 'breakfast'
    q = request.GET.get('q', '').strip()
    results = list(search_foods(request.user, q)[:20]) if q else []
    return render(request, 'tracker/meal_add_search.html', {
        'day': day, 'meal': meal, 'meal_types': MealLog.MEAL_TYPES, 'q': q, 'results': results,
    })


def _save_item(item, food, unit, quantity, grams):
    """Fill an item's snapshot fields from the food's CURRENT values."""
    n = meals.line_nutrients(food, grams)
    item.food, item.food_name = food, food.display_name
    item.food_unit, item.unit_name = unit, (unit.name if unit else 'g')
    item.quantity, item.grams = quantity, grams
    item.kcal, item.protein, item.carb, item.fat = n.kcal, n.protein, n.carb, n.fat
    item.fiber, item.sugar, item.sodium_mg = n.fiber, n.sugar, n.sodium_mg


def meal_add_food(request, food_pk):
    food = get_object_or_404(visible_foods(request.user), pk=food_pk)
    units = list(food.units.all())
    initial = {'date': parse_day(request.GET.get('date')), 'meal_type': request.GET.get('meal', 'breakfast'),
               'unit': 'g', 'quantity': Decimal('100')}
    form = MealItemForm(request.POST or None, initial=initial, food_units=units)
    if request.method == 'POST' and form.is_valid():
        cd = form.cleaned_data
        unit = form.unit_obj()
        grams = meals.to_grams(cd['quantity'], unit.grams if unit else None)
        with transaction.atomic():
            log, _ = MealLog.objects.get_or_create(
                user=request.user, date=cd['date'], meal_type=cd['meal_type'])
            item = MealLogItem(meal=log)
            _save_item(item, food, unit, cd['quantity'], grams)
            item.save()
        messages.success(request, f'Đã thêm {food.display_name} vào {log.get_meal_type_display().lower()}.')
        return redirect(day_url('meal_day', cd['date']))
    return render(request, 'tracker/meal_item_form.html', {
        'form': form, 'food': food, 'unit_grams': {str(u.pk): str(u.grams) for u in units}, 'adding': True,
        'back': day_url('meal_add_search', initial['date'], meal=initial['meal_type']),
    })


def _own_item(request, pk):
    return get_object_or_404(
        MealLogItem.objects.select_related('meal', 'food', 'food_unit'),
        pk=pk, meal__user=request.user)


def meal_item_edit(request, pk):
    item = _own_item(request, pk)
    food, unit0 = item.food, item.food_unit
    if food is not None and not visible_foods(request.user).filter(pk=food.pk).exists():
        food = None  # not expected; treat like a deleted food
    units = list(food.units.all()) if food else []
    initial = {'unit': str(unit0.pk) if unit0 and any(u.pk == unit0.pk for u in units) else 'g',
               'quantity': item.quantity}
    if initial['unit'] == 'g' and item.unit_name != 'g':  # unit vanished: show grams
        initial['quantity'] = item.grams
    form = MealItemForm(request.POST or None, initial=initial, food_units=units,
                        gram_only=food is None, fixed_meal=True)
    if request.method == 'POST' and form.is_valid():
        cd = form.cleaned_data
        unit = form.unit_obj()
        grams = meals.to_grams(cd['quantity'], unit.grams if unit else None)
        if food is not None:
            _save_item(item, food, unit, cd['quantity'], grams)
        else:  # food deleted: rescale the stored snapshot
            n = meals.scale_snapshot(item, grams)
            item.food_unit, item.unit_name, item.quantity, item.grams = None, 'g', cd['quantity'], grams
            item.kcal, item.protein, item.carb, item.fat = n.kcal, n.protein, n.carb, n.fat
            item.fiber, item.sugar, item.sodium_mg = n.fiber, n.sugar, n.sodium_mg
        item.save()
        messages.success(request, 'Đã cập nhật dòng.')
        return redirect(day_url('meal_day', item.meal.date))
    return render(request, 'tracker/meal_item_form.html', {
        'form': form, 'food': food, 'item': item, 'unit_grams': {str(u.pk): str(u.grams) for u in units}, 'adding': False,
        'back': day_url('meal_day', item.meal.date),
    })


@require_POST
def meal_item_delete(request, pk):
    item = _own_item(request, pk)
    day = item.meal.date
    meal = item.meal
    item.delete()
    if not meal.items.exists():
        meal.delete()
    messages.success(request, 'Đã xóa dòng.')
    return redirect(day_url('meal_day', day))
