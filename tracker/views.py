from datetime import date

from django.contrib import messages
from django.shortcuts import redirect, render

from .forms import BodyProfileForm
from .models import BodyProfile
from .services import nutrition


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
    return render(request, 'tracker/profile_form.html', {'form': form})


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
