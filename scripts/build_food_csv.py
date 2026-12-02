"""Build the trimmed food dataset from the raw USDA FoodData Central SR Legacy CSVs.

Usage:
    python scripts/build_food_csv.py <raw_sr_legacy_dir> [--out data]

Input : the unzipped "FoodData_Central_sr_legacy_food_csv_2018-04" folder (USDA, CC0).
Output: data/foods_sr_legacy.csv       one row per food, values per 100 g
        data/food_units_sr_legacy.csv  household units (grams per one unit)

Nothing is invented: every nutrition value is copied from the USDA files. The script
only filters foods, keeps a few nutrients and reshapes the tables (see data/README.md).
Standard library only; deterministic, so re-running gives the same files.

Selection (which foods are kept, never which numbers):
  1. keep food categories of everyday ingredients;
  2. keep short, generic, unbranded descriptions that mention an everyday ingredient
     from COMMON (or start with one of KEEP_PREFIX);
  3. inside each category, pick round-robin across ingredient groups so every kind
     of ingredient is represented, preferring staples, raw/cooked, shorter names;
  4. drop near-duplicates that differ only by USDA grade (choice/select/all grades).
"""
import argparse
import csv
import re
from pathlib import Path

# USDA nutrient ids (nutrient.csv) -> output column
NUTRIENTS = {
    1008: 'kcal',        # Energy, kcal
    1003: 'protein_g',   # Protein
    1005: 'carb_g',      # Carbohydrate, by difference
    1004: 'fat_g',       # Total lipid (fat)
    1079: 'fiber_g',     # Fiber, total dietary
    2000: 'sugar_g',     # Sugars, total
    1093: 'sodium_mg',   # Sodium, Na
}
REQUIRED = ('kcal', 'protein_g', 'carb_g', 'fat_g')

# food_category.csv id -> name. Only everyday ingredient categories are kept.
KEEP_CATEGORIES = {
    1: 'Dairy and Egg Products',
    2: 'Spices and Herbs',
    4: 'Fats and Oils',
    5: 'Poultry Products',
    6: 'Soups, Sauces, and Gravies',
    9: 'Fruits and Fruit Juices',
    10: 'Pork Products',
    11: 'Vegetables and Vegetable Products',
    12: 'Nut and Seed Products',
    13: 'Beef Products',
    15: 'Finfish and Shellfish Products',
    16: 'Legumes and Legume Products',
    18: 'Baked Products',
    19: 'Sweets',
    20: 'Cereal Grains and Pasta',
}

MAX_PARTS = 8  # comma-separated parts of the description
DEFAULT_CAP = 25
CATEGORY_CAP = {
    'Vegetables and Vegetable Products': 62, 'Fruits and Fruit Juices': 26,
    'Finfish and Shellfish Products': 26, 'Beef Products': 20, 'Pork Products': 20,
    'Nut and Seed Products': 20, 'Fats and Oils': 18, 'Baked Products': 8,
    'Spices and Herbs': 5, 'Soups, Sauces, and Gravies': 4, 'Sweets': 4,
}

# Everyday ingredients, matched against the first two parts of the description.
COMMON = (
    'milk', 'cheese', 'yogurt', 'egg', 'butter', 'cream',
    'chicken', 'turkey', 'duck',
    'apple', 'banana', 'orange', 'grape', 'strawberr', 'blueberr', 'mango', 'pineapple',
    'watermelon', 'avocado', 'pear', 'peach', 'kiwi', 'lemon', 'papaya', 'grapefruit',
    'melon', 'cherr', 'plum', 'tangerine', 'pomegranate', 'coconut', 'guava', 'lime', 'kiwifruit',
    'jackfruit', 'lychee', 'longan', 'durian', 'persimmon', 'fig',
    'potato', 'tomato', 'onion', 'cabbage', 'cucumber', 'carrot', 'pumpkin', 'spinach', 'broccoli',
    'garlic', 'mushroom', 'corn', 'pepper', 'sprouts', 'gourd', 'squash', 'eggplant', 'cauliflower',
    'celery', 'lettuce', 'peas', 'zucchini', 'asparagus', 'kale', 'radish', 'beets',
    'waterspinach', 'chayote', 'taro', 'cassava', 'okra', 'beans, snap',
    'bamboo', 'lotus', 'mustard greens', 'chard', 'leeks', 'cilantro', 'parsley', 'dill',
    'beef', 'pork', 'bacon', 'ham',
    'salmon', 'tuna', 'tilapia', 'cod', 'mackerel', 'sardine', 'shrimp', 'squid', 'crab',
    'catfish', 'trout', 'anchovy', 'herring', 'bass', 'carp', 'octopus', 'clam', 'oyster',
    'bean', 'soybean', 'lentil', 'chickpea', 'tofu', 'soy', 'peanut', 'hummus', 'natto', 'tempeh',
    'almond', 'cashew', 'walnut', 'pistachio', 'sunflower', 'sesame', 'chia', 'flax', 'pecan',
    'olive', 'canola', 'vegetable oil', 'margarine', 'mayonnaise', 'lard',
    'rice', 'oat', 'pasta', 'spaghetti', 'noodle', 'quinoa', 'barley', 'wheat', 'macaroni',
    'bread', 'bagel', 'tortilla', 'muffin', 'cracker', 'pancake', 'roll',
)
# Foods kept by their exact beginning (condiments, oils, herbs), even if EXCLUDE_WORDS match.
KEEP_PREFIX = (
    'oil, olive', 'oil, canola', 'oil, coconut', 'oil, soybean', 'oil, sunflower',
    'oil, peanut', 'oil, sesame', 'oil, corn', 'oil, palm', 'oil, vegetable',
    'sauce, fish', 'soy sauce', 'sugars, granulated', 'sugars, brown', 'honey',
    'ginger root, raw', 'coriander (cilantro) leaves, raw', 'basil, fresh', 'lemon grass',
    'spearmint, fresh',
)
EXCLUDE_WORDS = (
    'babyfood', 'infant', 'formula', 'imitation', 'substitute', 'dehydrated',
    'canned', 'frozen', 'dried', 'dry mix', 'powder', 'brand', 'mcdonald',
    'burger king', 'kfc', 'pillsbury', 'kraft', 'usda commodity', 'game meat',
    'fat-free', 'reduced fat', 'low fat', 'lowfat', 'nonfat', 'light',
    'variety meats', 'by-products', 'separable fat', 'salt pork', 'grease', 'fish oil',
    'giblets', 'skin only', 'skin (', 'cookies', 'archway', 'pepperidge', "andrea's",
    'with added solution', 'refrigerated dough', 'eggnog', 'ice cream', 'sauce', 'juice',
    'peel', 'oil, ', 'imported', 'australian', 'new zealand', 'shake', 'meatless', 'tofu yogurt', 'carcass', 'emu', 'ostrich', 'soup',
    'candies', 'salad dressing', 'glazed', 'spreads',
)
# Staples for people who train and cook at home; ranked first inside their group.
STAPLES = (
    'breast, meat only', 'breast, skinless, boneless', 'sirloin', 'tenderloin', 'ground',
    'egg, whole', 'milk, whole', 'rice, white, long-grain, regular', 'rice, brown, long-grain', 'oats', 'sweet potato, raw',
    'sweet potato, cooked', 'pumpkin, raw',
    'tofu, raw', 'salmon, atlantic', 'tuna', 'whole-wheat', 'bread, white', 'yogurt, plain',
    'bananas, raw', 'apples, raw', 'oranges, raw', 'broccoli, raw', 'spinach, raw',
    'potatoes, white', 'cheese, cheddar', 'butter, salted', 'oil, olive',
    'belly, raw', 'shoulder', 'center loin', 'shrimp, raw', 'tilapia',
)
# Always kept (matched by the exact beginning of the USDA description), so the most
# common home ingredients are never lost to the per-category cap.
MUST_HAVE = (
    'rice, white, long-grain, regular, raw, enriched', 'rice, white, long-grain, regular, enriched, cooked',
    'rice, brown, long-grain, raw', 'rice, brown, long-grain, cooked',
    'chicken, broilers or fryers, breast, meat only, cooked, roasted',
    'chicken, broiler or fryers, breast, skinless, boneless, meat only, raw',
    'bread, white, commercially prepared', 'oats', 'egg, whole, cooked, hard-boiled',
    'egg, whole, raw', 'pork, fresh, belly, raw', 'milk, whole, 3.25% milkfat, with added vitamin D',
    'tomatoes, red, ripe, raw', 'onions, spring', 'peppers, sweet, red, raw', 'corn, sweet, yellow, raw',
    'mushrooms, white, raw', 'cabbage, chinese (pak-choi), raw', 'cabbage, chinese (pe-tsai), raw',
    'lettuce, green leaf, raw', 'potatoes, boiled, cooked in skin, flesh, without salt',
    'sweet potato, cooked, boiled, without skin', 'spinach, cooked, boiled, drained, without salt',
    'broccoli, cooked, boiled, drained, without salt', 'carrots, cooked, boiled, drained, without salt',
    'mung beans, mature seeds, sprouted, raw', 'lemons, raw, without peel',
    'potatoes, white, flesh and skin, raw',
    'pork, fresh, shoulder, whole, separable lean and fat, raw',
    'pork, fresh, loin, whole, separable lean and fat, raw',
)
# These categories are kept only through KEEP_PREFIX (condiments, herbs, sugar).
ONLY_PREFIX_CATEGORIES = {2, 6, 19}
COOKED_WORDS = ('cooked', 'boiled', 'roasted', 'grilled', 'broiled', 'baked',
                'fried', 'steamed', 'stewed', 'braised', 'poached', 'scrambled')


def read(raw: Path, name: str):
    with open(raw / f'{name}.csv', encoding='utf-8', newline='') as f:
        yield from csv.DictReader(f)


def state_of(description: str) -> str:
    low = description.lower()
    if re.search(r'\b(raw|uncooked)\b', low):
        return 'raw'
    if any(re.search(rf'\b{w}\b', low) for w in COOKED_WORDS):
        return 'cooked'
    return 'other'


def word_match(word: str, text: str) -> bool:
    """Whole-word match (singular or plural), so 'butter' does not match 'butterbur'."""
    if ' ' in word or ',' in word:
        return word in text
    forms = {word, word + 's', word + 'es', word + 'ies'}
    if word.endswith('y'):
        forms.add(word[:-1] + 'ies')
    return any(tok in forms for tok in re.split(r'[^a-z]+', text))


def group_of(low: str):
    """Ingredient group index: KEEP_PREFIX first, then the first COMMON word in the head."""
    for i, p in enumerate(KEEP_PREFIX):
        if low.startswith(p):
            return i
    head = ', '.join(low.split(', ')[:2])
    for i, w in enumerate(COMMON):
        if word_match(w, head):
            return len(KEEP_PREFIX) + i
    return None


def dedupe_key(low: str) -> str:
    """Same food ignoring USDA grade wording and parenthetical notes."""
    low = re.sub(r'\([^)]*\)', '', low)
    low = re.sub(r', (all grades|choice|select|prime)\b', '', low)
    return re.sub(r'\s+', ' ', low).strip(' ,')


def diversify(items):
    """Order a group so different variants (e.g. 'rice, brown' / 'rice, white', raw / cooked) come first."""
    seen, first, rest = set(), [], []
    for f in items:
        head = (', '.join(f['description'].lower().split(', ')[:2]), f['state'])
        (rest if head in seen else first).append(f)
        seen.add(head)
    return first + rest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('raw', type=Path)
    ap.add_argument('--out', type=Path, default=Path('data'))
    args = ap.parse_args()
    raw, out = args.raw, args.out
    out.mkdir(parents=True, exist_ok=True)

    ndb = {r['fdc_id']: r['NDB_number'] for r in read(raw, 'sr_legacy_food')}

    candidates = {}
    for r in read(raw, 'food'):
        cat = int(r['food_category_id'] or 0)
        desc = r['description'].strip()
        low = desc.lower()
        if cat not in KEEP_CATEGORIES or len(desc.split(', ')) > MAX_PARTS:
            continue
        keep_prefix = low.startswith(KEEP_PREFIX)
        if cat in ONLY_PREFIX_CATEGORIES and not keep_prefix:
            continue
        checked = low.replace('without peel', '').replace('with peel', '').replace('peeled', '')  # cucumber etc. are fine
        if any(w in checked for w in EXCLUDE_WORDS) and not keep_prefix:
            continue
        group = group_of(low)
        if group is None:
            continue  # not an everyday ingredient
        if any(t.isupper() and len(t) >= 4 for t in desc.replace(',', ' ').split()):
            continue  # brand names are written in capitals (e.g. HORMEL)
        candidates[r['fdc_id']] = {
            'fdc_id': r['fdc_id'], 'ndb_number': ndb.get(r['fdc_id'], ''), 'description': desc,
            'category': KEEP_CATEGORIES[cat], 'state': state_of(desc), '_group': group,
        }

    values = {}
    wanted = set(NUTRIENTS)
    for r in read(raw, 'food_nutrient'):
        fdc = r['fdc_id']
        nid = int(r['nutrient_id'])
        if fdc in candidates and nid in wanted and r['amount'] != '':
            values.setdefault(fdc, {})[NUTRIENTS[nid]] = r['amount']

    def item_rank(food):
        low = food['description'].lower()
        staple = 0 if any(w in low for w in STAPLES) else 1
        state = {'raw': 0, 'cooked': 1, 'other': 2}[food['state']]
        return (staple, state, len(food['description'].split(', ')), len(food['description']),
                food['description'])

    # category -> group -> ranked, de-duplicated foods that have all required nutrients
    pools = {}
    for food in sorted(candidates.values(), key=item_rank):
        v = values.get(food['fdc_id'], {})
        if not all(k in v for k in REQUIRED):
            continue
        group = pools.setdefault(food['category'], {}).setdefault(food['_group'], [])
        key = dedupe_key(food['description'].lower())
        if any(g['_key'] == key for g in group):
            continue
        group.append({**food, '_key': key,
                      '_must': food['description'].lower().startswith(MUST_HAVE),
                      **{c: v.get(c, '') for c in NUTRIENTS.values()}})

    foods = []
    for cat in sorted(pools):
        cap = CATEGORY_CAP.get(cat, DEFAULT_CAP)
        groups = [diversify(pools[cat][g]) for g in sorted(pools[cat])]
        picked = [f for g in groups for f in g if f['_must']]
        rnd = 0
        while len(picked) < cap and any(len(g) > rnd for g in groups):
            for g in groups:
                if len(g) > rnd and len(picked) < cap and g[rnd] not in picked:
                    picked.append(g[rnd])
            rnd += 1
        foods.extend(sorted(picked, key=lambda f: f['description']))
    keep = {f['fdc_id'] for f in foods}

    fields = ['fdc_id', 'ndb_number', 'description', 'category', 'state',
              'kcal', 'protein_g', 'carb_g', 'fat_g', 'fiber_g', 'sugar_g', 'sodium_mg']
    with open(out / 'foods_sr_legacy.csv', 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(foods)

    units = {r['id']: r['name'] for r in read(raw, 'measure_unit')}
    rows = []
    for p in read(raw, 'food_portion'):
        if p['fdc_id'] not in keep or not p['gram_weight'] or not p['amount']:
            continue
        amount = float(p['amount'])
        if amount <= 0:
            continue
        unit = units.get(p['measure_unit_id'], '')
        modifier = p['modifier'].strip()
        label = modifier if unit in ('', 'undetermined') else (f'{unit}, {modifier}' if modifier else unit)
        if not label:
            continue
        rows.append({'fdc_id': p['fdc_id'], 'unit_name': label,
                     'grams_per_unit': f'{float(p["gram_weight"]) / amount:.2f}'})
    rows.sort(key=lambda r: (r['fdc_id'], r['unit_name']))
    with open(out / 'food_units_sr_legacy.csv', 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['fdc_id', 'unit_name', 'grams_per_unit'])
        w.writeheader()
        w.writerows(rows)

    by_cat = {}
    for fd in foods:
        by_cat[fd['category']] = by_cat.get(fd['category'], 0) + 1
    print(f'foods: {len(foods)}  units: {len(rows)}')
    for cat in sorted(by_cat):
        print(f'  {cat}: {by_cat[cat]}')


if __name__ == '__main__':
    main()
