from datetime import date
from decimal import Decimal

from django import forms

from .models import BodyProfile


class BodyProfileForm(forms.ModelForm):
    class Meta:
        model = BodyProfile
        fields = ['sex', 'birth_date', 'height_cm', 'weight_kg', 'activity_level', 'goal']
        widgets = {'birth_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            field.widget.attrs['class'] = css

    def clean_birth_date(self):
        value = self.cleaned_data['birth_date']
        age = (date.today() - value).days // 365
        if value >= date.today() or not 10 <= age <= 100:
            raise forms.ValidationError('Tuổi phải từ 10 đến 100.')
        return value

    def clean_height_cm(self):
        value = self.cleaned_data['height_cm']
        if not Decimal('100') <= value <= Decimal('250'):
            raise forms.ValidationError('Chiều cao phải từ 100 đến 250 cm.')
        return value

    def clean_weight_kg(self):
        value = self.cleaned_data['weight_kg']
        if not Decimal('30') <= value <= Decimal('300'):
            raise forms.ValidationError('Cân nặng phải từ 30 đến 300 kg.')
        return value
