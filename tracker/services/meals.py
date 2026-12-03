"""Pure-Python meal calculations (Decimal only, no Django imports).

Conversion to grams:
  gram = quantity;  household unit = quantity x grams-per-unit (FoodUnit).
  Millilitres are NOT supported: Food has no density column (documented limit).
Line value = grams / 100 x value per 100 g; lines add up to a meal, meals to a day.

Optional values (fiber, sugar, sodium) are "unknown", not 0. A line has None when
its food has no value. A total is the sum of the KNOWN lines (None if no line
knows it) and `partial` lists the fields where at least one line was unknown, so
the UI can show "ít nhất" instead of a falsely exact number.
"""
from dataclasses import dataclass, field
from decimal import Decimal

HUNDRED = Decimal('100')
ZERO = Decimal('0')
CENT = Decimal('0.01')

REQUIRED = ('kcal', 'protein', 'carb', 'fat')
OPTIONAL = ('fiber', 'sugar', 'sodium_mg')


@dataclass(frozen=True)
class Nutrients:
    kcal: Decimal = ZERO
    protein: Decimal = ZERO
    carb: Decimal = ZERO
    fat: Decimal = ZERO
    fiber: Decimal | None = None
    sugar: Decimal | None = None
    sodium_mg: Decimal | None = None
    partial: frozenset = field(default_factory=frozenset)  # optional fields with unknown parts


def to_grams(quantity: Decimal, grams_per_unit: Decimal | None = None) -> Decimal:
    """Grams for `quantity` (grams if grams_per_unit is None, else units)."""
    if quantity <= 0:
        raise ValueError('quantity must be positive')
    if grams_per_unit is None:
        return quantity
    if grams_per_unit <= 0:
        raise ValueError('grams per unit must be positive')
    return quantity * grams_per_unit


def _scale(per_100g: Decimal | None, grams: Decimal) -> Decimal | None:
    if per_100g is None:
        return None
    return (grams / HUNDRED * per_100g).quantize(CENT)  # stored with 2 decimals


def line_nutrients(food, grams: Decimal) -> Nutrients:
    """Nutrients of `grams` of a food. `food` needs kcal_100g, protein_100g,
    carb_100g, fat_100g, fiber_100g, sugar_100g, sodium_mg_100g attributes."""
    missing = frozenset(
        name for name, attr in
        (('fiber', 'fiber_100g'), ('sugar', 'sugar_100g'), ('sodium_mg', 'sodium_mg_100g'))
        if getattr(food, attr) is None
    )
    return Nutrients(
        kcal=_scale(food.kcal_100g, grams),
        protein=_scale(food.protein_100g, grams),
        carb=_scale(food.carb_100g, grams),
        fat=_scale(food.fat_100g, grams),
        fiber=_scale(food.fiber_100g, grams),
        sugar=_scale(food.sugar_100g, grams),
        sodium_mg=_scale(food.sodium_mg_100g, grams),
        partial=missing,
    )


def scale_snapshot(item, new_grams: Decimal) -> Nutrients:
    """Rescale a stored line (item has grams, kcal, ... snapshot fields) to new_grams.
    Used when the source food no longer exists."""
    factor = new_grams / item.grams

    def f(v):
        return None if v is None else (v * factor).quantize(CENT)

    missing = frozenset(n for n in OPTIONAL if getattr(item, n) is None)
    return Nutrients(
        kcal=f(item.kcal), protein=f(item.protein), carb=f(item.carb), fat=f(item.fat),
        fiber=f(item.fiber), sugar=f(item.sugar), sodium_mg=f(item.sodium_mg), partial=missing,
    )


def item_nutrients(item) -> Nutrients:
    """View a stored MealLogItem snapshot as Nutrients."""
    return Nutrients(
        kcal=item.kcal, protein=item.protein, carb=item.carb, fat=item.fat,
        fiber=item.fiber, sugar=item.sugar, sodium_mg=item.sodium_mg,
        partial=frozenset(n for n in OPTIONAL if getattr(item, n) is None),
    )


def sum_nutrients(parts) -> Nutrients:
    """Add lines into a meal, or meals into a day."""
    parts = list(parts)
    req = {n: sum((getattr(p, n) for p in parts), ZERO) for n in REQUIRED}
    opt, partial = {}, set()
    for n in OPTIONAL:
        known = [getattr(p, n) for p in parts if getattr(p, n) is not None]
        opt[n] = sum(known, ZERO) if known else None
        if opt[n] is not None and (len(known) < len(parts) or any(n in p.partial for p in parts)):
            partial.add(n)
    return Nutrients(**req, **opt, partial=frozenset(partial))


def percent_of(value: Decimal, target: Decimal) -> int:
    """Whole percent of a target (0 when the target is 0); may exceed 100."""
    if not target:
        return 0
    return int((value / target * HUNDRED).quantize(Decimal('1')))
