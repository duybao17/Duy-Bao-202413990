"""Pure-Python body metrics: BMI, estimated body fat (PBF), fat mass (BFM) and
lean mass (LBM). Decimal only, no Django imports.

These are TRACKING figures only. They are not used to compute nutrition targets
(protein is based on body weight, not on lean mass). Reference only, not medical advice.
"""
from dataclasses import dataclass
from decimal import Decimal

from .nutrition import round1

D = Decimal
HUNDRED = D('100')

# WHO adult BMI cut-offs (kg/m2)
BMI_UNDERWEIGHT_BELOW = D('18.5')
BMI_OVERWEIGHT_FROM = D('25')
BMI_OBESE_FROM = D('30')

# CUN-BAE applicability: the equation was developed on adults aged 18-80.
CUNBAE_MIN_AGE = 18
CUNBAE_MAX_AGE = 80
CUNBAE_SEE = D('4.7')  # standard error of the estimate, percentage points (approx.)

PBF_NOTE_AGE = 'Công thức ước lượng chỉ áp dụng cho tuổi từ 18 đến 80.'
PBF_NOTE_RANGE = 'Kết quả ước lượng nằm ngoài khoảng hợp lý nên không hiển thị.'


@dataclass(frozen=True)
class BodyMetrics:
    bmi: Decimal
    bmi_category: str
    pbf: Decimal | None
    bfm: Decimal | None
    lbm: Decimal | None
    lbm_pct: Decimal | None
    bfm_pct: Decimal | None
    pbf_note: str  # empty when pbf is available


def calc_bmi(weight_kg: Decimal, height_cm: Decimal) -> Decimal:
    """BMI = kg / m^2."""
    if weight_kg <= 0 or height_cm <= 0:
        raise ValueError('weight and height must be positive')
    m = height_cm / HUNDRED
    return weight_kg / (m * m)


def bmi_category(bmi: Decimal) -> str:
    """WHO adult classification (not valid for children or as a diagnosis)."""
    if bmi < BMI_UNDERWEIGHT_BELOW:
        return 'Thiếu cân'
    if bmi < BMI_OVERWEIGHT_FROM:
        return 'Bình thường'
    if bmi < BMI_OBESE_FROM:
        return 'Thừa cân'
    return 'Béo phì'


def estimate_pbf(sex: str, age: int, bmi: Decimal) -> Decimal | None:
    """Body fat percentage by the CUN-BAE equation.

    Source: Gomez-Ambrosi J. et al., Diabetes Care 2012;35(2):383-388,
    doi:10.2337/dc11-1334.
      BF% = -44.988 + 0.503*age + 10.689*s + 3.172*BMI - 0.026*BMI^2
            + 0.181*BMI*s - 0.02*BMI*age - 0.005*BMI^2*s + 0.00021*BMI^2*age
    where s = 0 for men and 1 for women (NOTE: BodyProfile stores 'M'/'F').

    Limits: developed on white adults aged 18-80, SEE about 4.7 percentage
    points; take care with other ethnic groups. Returns None outside 18-80 or if
    the result is outside (0, 100).
    """
    if not CUNBAE_MIN_AGE <= age <= CUNBAE_MAX_AGE:
        return None
    s = D(1) if sex == 'F' else D(0)
    a = D(age)
    b2 = bmi * bmi
    pbf = (D('-44.988') + D('0.503') * a + D('10.689') * s + D('3.172') * bmi
           - D('0.026') * b2 + D('0.181') * bmi * s - D('0.02') * bmi * a
           - D('0.005') * b2 * s + D('0.00021') * b2 * a)
    if not D(0) < pbf < HUNDRED:
        return None
    return pbf


def calc_bfm(weight_kg: Decimal, pbf: Decimal) -> Decimal:
    """Fat mass (kg) = weight x PBF / 100."""
    return weight_kg * pbf / HUNDRED


def calc_lbm(weight_kg: Decimal, bfm: Decimal) -> Decimal:
    """Lean (fat-free) mass (kg) = weight - fat mass."""
    return weight_kg - bfm


def body_metrics(sex: str, age: int, weight_kg: Decimal, height_cm: Decimal) -> BodyMetrics:
    """All metrics at once; values rounded to 1 decimal for display."""
    bmi = calc_bmi(weight_kg, height_cm)
    category = bmi_category(bmi)
    pbf = estimate_pbf(sex, age, bmi)
    if pbf is None:
        note = PBF_NOTE_AGE if not CUNBAE_MIN_AGE <= age <= CUNBAE_MAX_AGE else PBF_NOTE_RANGE
        return BodyMetrics(round1(bmi), category, None, None, None, None, None, note)
    bfm = calc_bfm(weight_kg, pbf)
    lbm = calc_lbm(weight_kg, bfm)
    return BodyMetrics(
        round1(bmi), category, round1(pbf), round1(bfm), round1(lbm),
        round1(lbm / weight_kg * HUNDRED), round1(bfm / weight_kg * HUNDRED), '',
    )
