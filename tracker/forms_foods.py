from decimal import Decimal

from django import forms
from django.db.models import Q

from .models import Food, FoodUnit
from .services import categories as category_names

MAX_KCAL_100G = Decimal('900')       # pure fat is about 900 kcal per 100 g
MAX_MACRO_SUM = Decimal('100')       # protein + carb + fat cannot exceed 100 g per 100 g
MAX_SODIUM_MG = Decimal('40000')     # pure salt has roughly 39 000 mg sodium per 100 g
MAX_UNIT_GRAMS = Decimal('5000')


def _style(form):
    for field in form.fields.values():
        css = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
        field.widget.attrs['class'] = css


class FoodForm(forms.ModelForm):
    """Create / edit a user's own food. Values are per 100 g."""

    category_choice = forms.ChoiceField(label='Nhóm', required=False)
    category_new = forms.CharField(label='Hoặc nhập nhóm khác', required=False, max_length=100)

    class Meta:
        model = Food
        fields = ['name_vi', 'state', 'kcal_100g', 'protein_100g', 'carb_100g', 'fat_100g',
                  'fiber_100g', 'sugar_100g', 'sodium_mg_100g']
        labels = {
            'name_vi': 'Tên món',
            'state': 'Trạng thái',
            'kcal_100g': 'Năng lượng (kcal / 100 g)',
            'protein_100g': 'Protein (g / 100 g)',
            'carb_100g': 'Carb (g / 100 g)',
            'fat_100g': 'Fat (g / 100 g)',
            'fiber_100g': 'Chất xơ (g / 100 g), tuỳ chọn',
            'sugar_100g': 'Đường (g / 100 g), tuỳ chọn',
            'sodium_mg_100g': 'Natri (mg / 100 g), tuỳ chọn',
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['name_vi'].required = True
        self.fields['state'].choices = Food.STATE_CHOICES
        for name in ('kcal_100g', 'protein_100g', 'carb_100g', 'fat_100g'):
            self.fields[name].required = True
        for name, f in self.fields.items():
            if isinstance(f, forms.DecimalField):
                f.widget.attrs.update({'min': '0', 'step': '0.01', 'inputmode': 'decimal'})
        names = (Food.objects.filter(Q(created_by__isnull=True) | Q(created_by=user))
                 .exclude(category='').order_by('category')
                 .values_list('category', flat=True).distinct())
        choices = sorted(((c, category_names.category_vi(c)) for c in names), key=lambda x: x[1])
        self.fields['category_choice'].choices = [('', '— Chọn nhóm —')] + choices
        if self.instance.pk and not self.is_bound:
            self.initial['category_choice'] = self.instance.category
        _style(self)

    def clean_name_vi(self):
        value = ' '.join(self.cleaned_data['name_vi'].split())
        if not value:
            raise forms.ValidationError('Tên món không được để trống.')
        return value

    def _non_negative(self, name):
        value = self.cleaned_data.get(name)
        if value is not None and value < 0:
            raise forms.ValidationError('Giá trị không được âm.')
        return value

    def clean_protein_100g(self):
        return self._non_negative('protein_100g')

    def clean_carb_100g(self):
        return self._non_negative('carb_100g')

    def clean_fat_100g(self):
        return self._non_negative('fat_100g')

    def clean_fiber_100g(self):
        return self._non_negative('fiber_100g')

    def clean_sugar_100g(self):
        return self._non_negative('sugar_100g')

    def clean_kcal_100g(self):
        return self._check_kcal()

    def _check_kcal(self):
        value = self._non_negative('kcal_100g')
        if value is not None and value > MAX_KCAL_100G:
            raise forms.ValidationError('Năng lượng tối đa 900 kcal / 100 g.')
        return value

    def clean_sodium_mg_100g(self):
        value = self._non_negative('sodium_mg_100g')
        if value is not None and value > MAX_SODIUM_MG:
            raise forms.ValidationError('Natri quá lớn so với 100 g thực phẩm.')
        return value

    def clean(self):
        data = super().clean()
        macros = [data.get(k) for k in ('protein_100g', 'carb_100g', 'fat_100g')]
        if all(m is not None for m in macros) and sum(macros) > MAX_MACRO_SUM:
            raise forms.ValidationError('Protein + carb + fat không thể vượt quá 100 g trên 100 g.')
        for k in ('fiber_100g', 'sugar_100g'):
            if data.get(k) is not None and data[k] > MAX_MACRO_SUM:
                self.add_error(k, 'Không thể vượt quá 100 g trên 100 g.')
        data['category'] = ' '.join((data.get('category_new') or '').split()) \
            or data.get('category_choice') or ''
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.name = obj.name_vi          # user's own food: the Vietnamese name is the only name
        obj.category = self.cleaned_data['category']
        obj.source = 'manual'
        obj.created_by = self.user
        if commit:
            obj.save()
        return obj


class FoodUnitForm(forms.ModelForm):
    class Meta:
        model = FoodUnit
        fields = ['name', 'grams']
        labels = {'name': 'Tên đơn vị (ví dụ: 1 bó, 1 chén)', 'grams': 'Gram mỗi đơn vị'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['grams'].widget.attrs.update({'min': '0', 'step': '0.01'})
        _style(self)

    def clean_name(self):
        return ' '.join(self.cleaned_data['name'].split())

    def clean_grams(self):
        value = self.cleaned_data['grams']
        if not Decimal('0') < value <= MAX_UNIT_GRAMS:
            raise forms.ValidationError('Gram mỗi đơn vị phải lớn hơn 0 và tối đa 5000.')
        return value


class BaseFoodUnitFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            if not hasattr(form, 'cleaned_data') or form.cleaned_data.get('DELETE'):
                continue
            name = (form.cleaned_data.get('name') or '').lower()
            if not name:
                continue
            if name in seen:
                raise forms.ValidationError('Tên đơn vị bị trùng: ' + form.cleaned_data['name'])
            seen.add(name)


FoodUnitFormSet = forms.inlineformset_factory(
    Food, FoodUnit, form=FoodUnitForm, formset=BaseFoodUnitFormSet,
    extra=4, can_delete=True,
)
