from datetime import date
from decimal import Decimal

from django import forms

from .models import MealLog

GRAM = 'g'
MAX_GRAMS = Decimal('10000')


class MealItemForm(forms.Form):
    """Add or edit one line. The unit is 'g' or the id of one of the food's units;
    the final numbers are always computed on the server from these inputs."""

    date = forms.DateField(label='Ngày', widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    meal_type = forms.ChoiceField(label='Bữa', choices=MealLog.MEAL_TYPES)
    unit = forms.ChoiceField(label='Đơn vị')
    quantity = forms.DecimalField(label='Số lượng', min_value=Decimal('0.01'), max_digits=8, decimal_places=2)

    def __init__(self, *args, food_units=(), gram_only=False, fixed_meal=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.food_units = {str(u.pk): u for u in food_units}
        choices = [(GRAM, 'gram (g)')]
        if not gram_only:
            choices += [(pk, str(u)) for pk, u in self.food_units.items()]
        self.fields['unit'].choices = choices
        for f in self.fields.values():
            f.widget.attrs['class'] = 'form-select' if isinstance(f.widget, forms.Select) else 'form-control'
        if fixed_meal:  # editing a line does not move it to another meal
            del self.fields['date'], self.fields['meal_type']
        else:
            self.fields['date'].initial = date.today()

    def clean(self):
        data = super().clean()
        qty, unit = data.get('quantity'), data.get('unit')
        if qty is not None and unit is not None:
            per = self.food_units[unit].grams if unit != GRAM else Decimal('1')
            if qty * per > MAX_GRAMS:
                self.add_error('quantity', 'Khối lượng tối đa 10.000 g mỗi dòng.')
        return data

    def unit_obj(self):
        """The chosen FoodUnit, or None for grams."""
        unit = self.cleaned_data['unit']
        return None if unit == GRAM else self.food_units[unit]
