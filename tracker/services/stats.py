"""Statistics helpers (pure Python, Decimal only, no Django imports).

Conventions:
  - A week is Monday..Sunday (ISO) and always has 7 entries.
  - A day is "logged" when it has at least one meal line. A day without lines is
    0 and marked not logged ("chưa ghi"); it is NOT the same as a day that was
    logged and happened to add up to 0.
  - The average per day divides ONLY by the number of logged days, so a week
    with 3 logged days is averaged over 3, not 7. The UI states this.
  - Energy share uses 4 / 4 / 9 kcal per gram of protein / carb / fat and is
    relative to the energy of these three macros (not to the kcal column).
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from .meals import percent_of

ZERO = Decimal('0')
HUNDRED = Decimal('100')
TENTH = Decimal('0.1')
KCAL_PER_G = {'protein': Decimal('4'), 'carb': Decimal('4'), 'fat': Decimal('9')}
FIELDS = ('kcal', 'protein', 'carb', 'fat')


@dataclass(frozen=True)
class DayStat:
    day: date
    kcal: Decimal = ZERO
    protein: Decimal = ZERO
    carb: Decimal = ZERO
    fat: Decimal = ZERO
    logged: bool = False


def week_start(day: date) -> date:
    """Monday of the week containing `day`."""
    return day - timedelta(days=day.weekday())


def build_week(start: date, totals: dict) -> list:
    """7 DayStat from `start`. `totals` maps date -> object with kcal, protein,
    carb, fat (only days that have meal lines should be present)."""
    out = []
    for i in range(7):
        d = start + timedelta(days=i)
        t = totals.get(d)
        if t is None:
            out.append(DayStat(day=d))
        else:
            out.append(DayStat(d, t.kcal, t.protein, t.carb, t.fat, logged=True))
    return out


def average(days) -> DayStat | None:
    """Mean per LOGGED day (see module docstring). None when no day is logged."""
    logged = [d for d in days if d.logged]
    if not logged:
        return None
    n = Decimal(len(logged))
    return DayStat(
        day=logged[0].day,
        **{f: sum((getattr(d, f) for d in logged), ZERO) / n for f in FIELDS},
        logged=True)


def percents_of_targets(stat, targets) -> dict:
    """Whole percent of the target for kcal/protein/carb/fat. `targets` has
    kcal, protein_g, carb_g, fat_g (a Targets from services.nutrition)."""
    return {
        'kcal': percent_of(stat.kcal, targets.kcal),
        'protein': percent_of(stat.protein, targets.protein_g),
        'carb': percent_of(stat.carb, targets.carb_g),
        'fat': percent_of(stat.fat, targets.fat_g),
    }


def energy_shares(protein: Decimal, carb: Decimal, fat: Decimal) -> dict:
    """Percent of macro energy from protein/carb/fat (1 decimal, 0 if no energy)."""
    kc = {'protein': protein * KCAL_PER_G['protein'],
          'carb': carb * KCAL_PER_G['carb'],
          'fat': fat * KCAL_PER_G['fat']}
    total = sum(kc.values(), ZERO)
    if not total:
        return {k: ZERO for k in kc}
    return {k: (v / total * HUNDRED).quantize(TENTH) for k, v in kc.items()}
