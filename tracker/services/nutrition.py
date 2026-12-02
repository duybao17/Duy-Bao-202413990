"""Pure-Python nutrition target calculations (Decimal only, no Django imports).

Assumed values (see docs/ASSUMPTIONS.md): fat share, protein factor, kcal
adjustment per goal. They are project choices, not medical advice.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

ACTIVITY_FACTORS = {
    'sedentary': Decimal('1.2'),
    'light': Decimal('1.375'),
    'moderate': Decimal('1.55'),
    'active': Decimal('1.725'),
    'very_active': Decimal('1.9'),
}

GOAL_ADJUSTMENTS = {
    'lose': Decimal('-500'),
    'maintain': Decimal('0'),
    'gain': Decimal('300'),
}

DEFAULT_PROTEIN_PER_KG = Decimal('1.6')
DEFAULT_FAT_SHARE = Decimal('0.25')


@dataclass(frozen=True)
class Targets:
    bmr: Decimal
    tdee: Decimal
    kcal: Decimal
    protein_g: Decimal
    fat_g: Decimal
    carb_g: Decimal


def age_on(birth_date: date, today: date) -> int:
    years = today.year - birth_date.year
    if (today.month, today.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def calc_bmr(sex: str, weight_kg: Decimal, height_cm: Decimal, age: int) -> Decimal:
    """Mifflin-St Jeor: male +5, female -161."""
    base = Decimal('10') * weight_kg + Decimal('6.25') * height_cm - Decimal('5') * age
    return base + (Decimal('5') if sex == 'M' else Decimal('-161'))


def calc_tdee(bmr: Decimal, activity: str) -> Decimal:
    return bmr * ACTIVITY_FACTORS[activity]


def calc_targets(
    sex: str,
    weight_kg: Decimal,
    height_cm: Decimal,
    age: int,
    activity: str,
    goal: str,
    protein_per_kg: Decimal = DEFAULT_PROTEIN_PER_KG,
    fat_share: Decimal = DEFAULT_FAT_SHARE,
) -> Targets:
    bmr = calc_bmr(sex, weight_kg, height_cm, age)
    tdee = calc_tdee(bmr, activity)
    kcal = max(tdee + GOAL_ADJUSTMENTS[goal], bmr)  # never below BMR
    protein = protein_per_kg * weight_kg
    fat = fat_share * kcal / Decimal('9')
    carb = max((kcal - Decimal('4') * protein - Decimal('9') * fat) / Decimal('4'), Decimal('0'))
    return Targets(bmr, tdee, kcal, protein, fat, carb)


def round1(value: Decimal) -> Decimal:
    return value.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
