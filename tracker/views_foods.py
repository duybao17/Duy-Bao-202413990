from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .forms_foods import FoodForm, FoodUnitFormSet
from .models import Food


def own_foods(user):
    """Only foods created by this user (shared foods are read-only, others' are hidden)."""
    return Food.objects.filter(created_by=user, source='manual')


def _save_form(request, food, title):
    form = FoodForm(request.POST or None, instance=food, user=request.user)
    # The formset is bound to the same instance; for a new food it gets its pk on save.
    formset = FoodUnitFormSet(request.POST or None, instance=food)
    if request.method == 'POST' and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            saved = form.save()
            formset.instance = saved
            formset.save()
        messages.success(request, f'Đã lưu món "{saved.display_name}".')
        return redirect('food_detail', pk=saved.pk)
    return render(request, 'tracker/food_form.html',
                  {'form': form, 'formset': formset, 'title': title, 'food': food})


def food_create(request):
    return _save_form(request, Food(), 'Thêm món mới')


def food_edit(request, pk):
    food = get_object_or_404(own_foods(request.user), pk=pk)
    return _save_form(request, food, 'Sửa món')


def food_delete(request, pk):
    food = get_object_or_404(own_foods(request.user), pk=pk)
    if request.method == 'POST':
        name = food.display_name
        food.delete()
        messages.success(request, f'Đã xóa món "{name}".')
        return redirect('food_list')
    return render(request, 'tracker/food_confirm_delete.html', {'food': food})
