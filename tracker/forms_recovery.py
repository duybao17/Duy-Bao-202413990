from decimal import Decimal

from django import forms

from .services import wellness


def _date_field():
    return forms.DateField(label='Ngày', widget=forms.HiddenInput(attrs={'type': 'hidden'}))


class _Base(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            if isinstance(f.widget, forms.CheckboxSelectMultiple):
                continue
            f.widget.attrs.setdefault('class', 'form-select' if isinstance(f.widget, forms.Select) else 'form-control')


class SleepForm(_Base):
    date = _date_field()
    night_hours = forms.DecimalField(
        label='Ngủ tối (giờ)', min_value=Decimal('0'), max_value=wellness.NIGHT_MAX,
        max_digits=4, decimal_places=1, widget=forms.NumberInput(attrs={'step': '0.1', 'inputmode': 'decimal'}))
    nap_hours = forms.DecimalField(
        label='Ngủ trưa (giờ)', min_value=Decimal('0'), max_value=wellness.NAP_MAX,
        max_digits=3, decimal_places=1, initial=Decimal('0'),
        widget=forms.NumberInput(attrs={'step': '0.1', 'inputmode': 'decimal'}))


class WaterForm(_Base):
    date = _date_field()
    liters = forms.DecimalField(
        label='Nước uống trong ngày (lít)', min_value=Decimal('0'), max_value=wellness.WATER_MAX,
        max_digits=5, decimal_places=2,
        widget=forms.NumberInput(attrs={'step': '0.05', 'inputmode': 'decimal'}))


class WorkoutForm(_Base):
    date = _date_field()
    slot = forms.ChoiceField(label='Buổi', choices=wellness.SLOTS)
    sport = forms.ChoiceField(label='Môn', choices=wellness.SPORTS)
    muscle_groups = forms.MultipleChoiceField(
        label='Nhóm cơ (khi tập gym)', choices=wellness.MUSCLES, required=False,
        widget=forms.CheckboxSelectMultiple)
    duration_minutes = forms.IntegerField(
        label='Thời lượng (phút)', min_value=wellness.MIN_MINUTES, max_value=wellness.MAX_MINUTES)

    def clean(self):
        cd = super().clean()
        if 'sport' in cd and 'muscle_groups' not in self.errors:
            try:
                cd['muscle_groups'] = wellness.clean_muscles(cd['sport'], cd.get('muscle_groups'))
            except ValueError as e:
                self.add_error('muscle_groups', str(e))
        return cd
