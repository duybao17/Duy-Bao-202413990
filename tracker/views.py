from datetime import date

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .body_helpers import metrics_for_profile
from .forms import BodyProfileForm
from .models import BodyProfile, Food
from .services import categories as category_names
from .services import nutrition, text


def profile(request):
    # Always scoped to request.user (the local user in single-user mode).
    instance = BodyProfile.objects.filter(user=request.user).first()
    form = BodyProfileForm(request.POST or None, instance=instance)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.user = request.user
        obj.save()
        messages.success(request, 'Đã lưu hồ sơ.')
        return redirect('dashboard')
    return render(request, 'tracker/profile_form.html', {
        'form': form, 'metrics': metrics_for_profile(instance)})


def dashboard(request):
    body = BodyProfile.objects.filter(user=request.user).first()
    if body is None:
        return redirect('profile')
    age = nutrition.age_on(body.birth_date, date.today())
    t = nutrition.calc_targets(
        body.sex, body.weight_kg, body.height_cm, age, body.activity_level, body.goal
    )
    context = {
        'body': body,
        'age': age,
        'metrics': metrics_for_profile(body),
        'bmr': round(t.bmr),
        'tdee': round(t.tdee),
        'kcal': round(t.kcal),
        'protein': nutrition.round1(t.protein_g),
        'fat': nutrition.round1(t.fat_g),
        'carb': nutrition.round1(t.carb_g),
        # share of target kcal (4 kcal/g protein and carb, 9 kcal/g fat)
        'protein_pct': round(t.protein_g * 4 / t.kcal * 100),
        'carb_pct': round(t.carb_g * 4 / t.kcal * 100),
        'fat_pct': round(t.fat_g * 9 / t.kcal * 100),
        'assumptions': {
            'protein_per_kg': nutrition.DEFAULT_PROTEIN_PER_KG,
            'fat_pct': int(nutrition.DEFAULT_FAT_SHARE * 100),
            'adjust': nutrition.GOAL_ADJUSTMENTS[body.goal],
        },
    }
    return render(request, 'tracker/dashboard.html', context)


def visible_foods(user):
    """Shared foods plus the user's own foods; never other users' foods."""
    return Food.objects.filter(Q(created_by__isnull=True) | Q(created_by=user))


def food_list(request):
    qs = visible_foods(request.user)
    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    mine = request.GET.get('mine') == '1'
    if mine:
        qs = qs.filter(created_by=request.user)
    for word in text.search_words(q):  # accent-insensitive, Vietnamese or English
        qs = qs.filter(search_key__contains=text.needle(word))
    if category:
        qs = qs.filter(category=category)
    page = Paginator(qs, 25).get_page(request.GET.get('page'))
    names = (visible_foods(request.user).exclude(category='')
             .order_by('category').values_list('category', flat=True).distinct())
    # (value kept as the original USDA name, label translated for display)
    categories = sorted(((c, category_names.category_vi(c)) for c in names), key=lambda x: x[1])
    return render(request, 'tracker/food_list.html', {
        'page': page, 'q': q, 'category': category, 'categories': categories,
        'total': qs.count(), 'mine': mine,
    })


def food_detail(request, pk):
    food = get_object_or_404(visible_foods(request.user), pk=pk)
    return render(request, 'tracker/food_detail.html', {'food': food, 'units': food.units.all()})
