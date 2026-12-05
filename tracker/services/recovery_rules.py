"""Recovery rules (health extension, phase 2): simple threshold rules over the
phase 1 records and the meal diary. Pure Python, Decimal only, no Django imports.

Short source notes (shown nowhere in the UI; the README carries the references):
  - Protein 1.4-2.0 g/kg/day and 0.25-0.4 g/kg per post-workout meal: ISSN 2017
    (Jager), Morton 2018, Kerksick 2017 (ISSN nutrient timing).
  - Carb per load band and 1.0-1.2 g/kg/h between two sessions: Thomas 2016
    (ACSM/AND/DC joint position stand).
  - Night sleep >= 7 h for adults: Watson 2015 (AASM/SRS consensus).
  - Nap under 30 min: Walsh 2021 (expert consensus for athletes).
  - Strength >= 2 days/week, 150 min/week of other activity: WHO 2020.
  - Each major muscle group >= 2 sessions/week: ACSM 2026, Schoenfeld 2016/2019.
  - Weight-loss pace 0.45-0.9 kg/week: CDC; keep resistance training while in
    deficit: ISSN 2026, Murphy 2022.
  - Gain: protein 1.6-2.2 g/kg and surplus 10-20 %: Iraki 2019 (narrative review).
  - Water base 2.0 L (men) / 1.6 L (women) of DRINKS: EFSA 2010 total water
    2.0/2.5 L, drinks about 80 %. +0.4-0.8 L per training hour: Thomas 2016.

PROJECT CONVENTIONS (estimates, not published thresholds): the training load
bands by total minutes, the carb band assigned to each load, the kcal "close to
target" tolerance of +-10 %, and the extra water range per training hour. Rows
that depend on them carry estimate=True.

Applies only to ages 18-64; outside that, or without a body profile, nothing is
judged. A missing record is reported as "not logged", never guessed.
"""
from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from .wellness import GYM, MUSCLE_LABEL, MUSCLES

D = Decimal
ZERO = D('0')
OK, WARN, NONE = 'ok', 'warn', 'none'

AGE_MIN, AGE_MAX = 18, 64

# Training load by total minutes of the day: (lowest minutes, key, label).
LOAD_BANDS = [(0, 'rest', 'Nghỉ'), (1, 'light', 'Nhẹ'), (45, 'moderate', 'Vừa'),
              (90, 'high', 'Cao'), (180, 'very_high', 'Rất cao')]
HEAVY_LOADS = ('high', 'very_high')

PROTEIN_LOW, PROTEIN_HIGH = D('1.4'), D('2.0')          # g/kg/day
CARB_RANGES = {                                           # g/kg/day per load
    'rest': (D('3'), D('5')), 'light': (D('3'), D('5')), 'moderate': (D('5'), D('7')),
    'high': (D('6'), D('10')), 'very_high': (D('8'), D('12')),
}
POST_PROTEIN = (D('0.25'), D('0.4'))                      # g/kg per post-workout meal
BETWEEN_CARB = (D('1.0'), D('1.2'))                       # g/kg per hour, first 4 h
WATER_BASE = {'M': D('2.0'), 'F': D('1.6')}               # litres of drinks per day
WATER_PER_HOUR = (D('0.4'), D('0.8'))                     # extra litres per training hour
SLEEP_MIN = D('7')
NAP_MAX_NOTE = D('0.5')
KCAL_TOLERANCE = D('0.10')                                # "close to target" = +-10 %
STRENGTH_DAYS_MIN = 2
MUSCLE_SESSIONS_MIN = 2
OTHER_MINUTES_MIN = 150
MAJOR_MUSCLES = [k for k, _ in MUSCLES if k != 'forearms']
MAX_TIPS = 5

LOSE_PROTEIN_MIN = D('1.6')
LOSE_DEFICIT_MAX = D('500')                               # kcal/day below maintenance
GAIN_PROTEIN = (D('1.6'), D('2.2'))
GAIN_SURPLUS_PCT = (D('10'), D('20'))                     # % above maintenance


# ------------------------------------------------------------------ helpers
STATUS_CHIP = {OK: 'Đạt', WARN: 'Cần chú ý', NONE: 'Chưa có dữ liệu'}
NO_DATA = 'Chưa có dữ liệu'


def _q(value, places=0, rounding=ROUND_HALF_UP) -> str:
    q = D(value).quantize(D(10) ** -places, rounding=rounding)
    return format(q, 'f').replace('.', ',')


def num(value, places=1) -> str:
    """Vietnamese number text: comma decimal, no trailing zeros ('1,4', '25')."""
    s = _q(value, places)
    if ',' in s:
        s = s.rstrip('0').rstrip(',')
    return s


def fix1(value) -> str:
    """One decimal, rounded UP, zero kept ('1,0', '0,6'): used for litres and hours."""
    return _q(_ceil(value, 1), 1)


def _ceil(value, places=0) -> Decimal:
    return D(value).quantize(D(10) ** -places, rounding=ROUND_CEILING)


def _thousands(value, rounding=ROUND_HALF_UP) -> str:
    return f"{int(D(value).quantize(D('1'), rounding=rounding)):,}".replace(',', '.')


@dataclass(frozen=True)
class Row:
    """One evaluated line. status: ok | warn | none (no data). `text` is the short
    result ('Thiếu 22 g', 'Đủ'); `items` are extra short sub-results."""
    key: str
    label: str
    status: str = NONE
    text: str = ''
    value: Decimal | None = None
    estimate: bool = False
    icon: str = ''
    note: str = ''
    items: tuple = ()
    meta: str = ''

    @property
    def verdict(self) -> str:
        return STATUS_CHIP[self.status]


@dataclass(frozen=True)
class Person:
    """What the rules need from the body profile (targets already computed)."""
    sex: str            # 'M' | 'F'
    weight_kg: Decimal
    age: int
    goal: str           # lose | maintain | gain
    bmr: Decimal
    tdee: Decimal
    kcal_target: Decimal


def applies(age) -> bool:
    return AGE_MIN <= age <= AGE_MAX


def load_level(minutes) -> tuple:
    """(key, label) of the training load for the total minutes of a day."""
    key, label = LOAD_BANDS[0][1:]
    for low, k, lab in LOAD_BANDS:
        if minutes >= low:
            key, label = k, lab
    return key, label


def _band(value, low, high=None):
    """('low', missing) | ('high', excess) | ('ok', 0), compared exactly."""
    if value < low:
        return 'low', low - value
    if high is not None and value > high:
        return 'high', value - high
    return 'ok', ZERO


def _grams_row(key, label, icon, grams, weight, low, high=None, meta=''):
    """Protein / carb: grams against low..high g/kg, compared in grams so edges
    are exact. Result is only the gap: 'Thiếu 22 g' / 'Đủ' / 'Vượt 15 g'."""
    if grams is None:
        return Row(key, label, NONE, NO_DATA, icon=icon, meta=meta)
    kind, gap = _band(grams, low * weight, None if high is None else high * weight)
    if kind == 'low':
        return Row(key, label, WARN, f'Thiếu {num(_ceil(gap), 0)} g', _ceil(gap), icon=icon, meta=meta)
    if kind == 'high':
        return Row(key, label, WARN, f'Vượt {num(_ceil(gap), 0)} g', _ceil(gap), icon=icon, meta=meta)
    return Row(key, label, OK, 'Đủ', ZERO, icon=icon, meta=meta)


def _kcal_row(key, eaten, target, meta=''):
    """Within +-10 % of the target = 'Gần đủ'; otherwise the gap in kcal."""
    if eaten is None:
        return Row(key, 'Kcal', NONE, NO_DATA, icon='bi-fire', meta=meta)
    kind, gap = _band(eaten, target * (1 - KCAL_TOLERANCE), target * (1 + KCAL_TOLERANCE))
    if kind == 'ok':
        return Row(key, 'Kcal', OK, 'Gần đủ', ZERO, True, 'bi-fire', meta=meta)
    over = eaten > target
    gap = _ceil(eaten - target if over else target - eaten)
    return Row(key, 'Kcal', WARN, f"{'Vượt' if over else 'Thiếu'} {_thousands(gap)} kcal", gap, True, 'bi-fire',
               meta=meta)


def _summary(rows, ok_line):
    """(status, headline, ok_count, total) of the criteria rows."""
    total, ok = len(rows), sum(1 for x in rows if x.status == OK)
    warn = sum(1 for x in rows if x.status == WARN)
    if not (ok or warn):
        return NONE, 'Chưa có dữ liệu để đánh giá.', ok, total
    if not warn:
        return OK, ok_line, ok, total
    return WARN, f'{warn} mục cần chú ý.', ok, total


# --------------------------------------------------------------------- day
@dataclass(frozen=True)
class DayEval:
    state: str = 'ok'                 # ok | no_profile | age
    load_label: str = ''
    minutes: int = 0
    rows: tuple = ()                  # protein, carb, kcal, water, sleep, tier
    tips: tuple = ()
    status: str = NONE                # of the whole day
    headline: str = ''
    ok_count: int = 0
    total: int = 0


def _gym_muscles(day) -> set:
    return {m for w in (day.workouts if day else ()) if w.sport == GYM for m in w.muscles}


def evaluate_day(person, day, prev_day, totals) -> DayEval:
    """Judge one day.

    person: Person or None (no body profile); day / prev_day: WellnessDay
    (prev_day may be None); totals: object with kcal, protein, carb (the day's
    diary total) or None when no meal is logged.
    """
    if person is None:
        return DayEval(state='no_profile')
    if not applies(person.age):
        return DayEval(state='age')
    w = person.weight_kg
    minutes = day.minutes
    level, level_label = load_level(minutes)
    logged = totals is not None

    protein = _grams_row('protein', 'Protein', 'bi-egg-fried', totals.protein if logged else None, w,
                         PROTEIN_LOW, PROTEIN_HIGH)
    lo, hi = CARB_RANGES[level]
    carb = _grams_row('carb', 'Carb', 'bi-basket', totals.carb if logged else None, w, lo, hi)
    kcal = _kcal_row('kcal', totals.kcal if logged else None, person.kcal_target)
    if logged and totals.kcal < person.bmr:
        kcal = replace(kcal, note='Thấp hơn BMR.')

    # Water: drinks only; training days need 0.4-0.8 L more per hour (lower bound is used).
    base = WATER_BASE[person.sex]
    w_lo = base + WATER_PER_HOUR[0] * D(minutes) / D(60)
    if day.water is None:
        water = Row('water', 'Nước', NONE, NO_DATA, icon='bi-droplet-half', estimate=bool(minutes))
    elif day.water < w_lo:
        miss = _ceil(w_lo - day.water, 1)
        water = Row('water', 'Nước', WARN, f'Thiếu {fix1(miss)} L', miss, bool(minutes), 'bi-droplet-half')
    else:
        water = Row('water', 'Nước', OK, 'Đủ', ZERO, bool(minutes), 'bi-droplet-half')

    # Sleep and recovery tier.
    night = day.night
    nap_note = 'Ngủ trưa nên dưới 30 phút.' if (day.nap or ZERO) >= NAP_MAX_NOTE else ''
    short_sleep = None
    if night is None:
        sleep = Row('sleep', 'Giấc ngủ', NONE, NO_DATA, icon='bi-moon-stars', note=nap_note)
        tier = Row('tier', 'Hồi phục', NONE, NO_DATA, icon='bi-heart-pulse', estimate=True)
    elif night >= SLEEP_MIN:
        sleep = Row('sleep', 'Giấc ngủ', OK, 'Đủ', night, icon='bi-moon-stars', note=nap_note)
        tier = Row('tier', 'Hồi phục', OK, 'Đủ', estimate=True, icon='bi-heart-pulse')
    else:
        short_sleep = _ceil(SLEEP_MIN - night, 1)
        sleep = Row('sleep', 'Giấc ngủ', WARN, f'Thiếu {fix1(short_sleep)} giờ', short_sleep,
                    icon='bi-moon-stars', note=nap_note)
        tier = Row('tier', 'Hồi phục', WARN, 'Ưu tiên nghỉ ngơi' if level in HEAVY_LOADS else 'Cần chú ý',
                   estimate=True, icon='bi-heart-pulse')
    rows = (protein, carb, kcal, water, sleep, tier)

    # Tips, in priority order: sleep, water, protein, carb, after training, muscles.
    tips = []
    if short_sleep is not None:
        tips.append(f'Ngủ thêm khoảng {fix1(short_sleep)} giờ.')
    if water.status == WARN:
        tips.append(f'Uống thêm khoảng {fix1(water.value)} L nước.')
    if protein.status == WARN and protein.text.startswith('Thiếu'):
        tips.append(f'Bổ sung thêm khoảng {num(protein.value, 0)} g protein.')
    if carb.status == WARN and carb.text.startswith('Thiếu'):
        tips.append(f'Bổ sung thêm khoảng {num(carb.value, 0)} g carb.')
    if day.workouts:
        p_lo, p_hi = (num(w * f, 0) for f in POST_PROTEIN)
        tip = f'Sau tập, ăn khoảng {p_lo}–{p_hi} g protein.'
        if len(day.workouts) >= 2:
            c_lo, c_hi = (num(w * f, 0) for f in BETWEEN_CARB)
            tip += f' Giữa hai buổi, carb {c_lo}–{c_hi} g mỗi giờ.'
        tips.append(tip)
    repeat = [MUSCLE_LABEL[k] for k, _ in MUSCLES if k in _gym_muscles(day) & _gym_muscles(prev_day)]
    if repeat:
        tips.append(f"Cân nhắc cho nghỉ nhóm cơ: {', '.join(repeat)}.")
    tips = tuple(tips[:MAX_TIPS])

    status, headline, ok_count, total = _summary(rows, 'Hôm nay các chỉ số đều ổn.')
    if not tips:
        tips = ('Hôm nay các chỉ số đều ổn.',) if status == OK else ('Chưa đủ dữ liệu để gợi ý.',)
    return DayEval('ok', level_label, minutes, rows, tips, status, headline, ok_count, total)


# -------------------------------------------------------------------- week
@dataclass(frozen=True)
class WeekEval:
    state: str = 'ok'                 # ok | no_profile | age
    empty: bool = False               # nothing recorded this week
    rows: tuple = ()
    tips: tuple = ()
    status: str = NONE
    headline: str = ''
    ok_count: int = 0
    total: int = 0
    goal: str = ''
    goal_title: str = ''
    roadmap: tuple = ()


GOAL_TITLES = {'lose': 'Giảm mỡ', 'maintain': 'Giữ cân', 'gain': 'Tăng cơ'}


def _mean(values):
    values = list(values)
    return sum(values, ZERO) / D(len(values)) if values else None


def _combine(*rows) -> str:
    st = [x.status for x in rows]
    if WARN in st:
        return WARN
    return OK if st and all(s == OK for s in st) else NONE


def _protein_week(avg, weight, low, high, key='protein'):
    return _grams_row(key, 'Protein', 'bi-egg-fried', avg, weight, low, high)


def evaluate_week(person, days, meals) -> WeekEval:
    """Judge a Monday..Sunday week.

    days: 7 WellnessDay; meals: {date: object with kcal, protein} for the days
    that have meal lines (others are absent). Averages divide only by the days
    that have data.
    """
    if person is None:
        return WeekEval(state='no_profile')
    if not applies(person.age):
        return WeekEval(state='age')
    w = person.weight_kg
    meal_days = [meals[d.day] for d in days if d.day in meals]
    slept = [d.night for d in days if d.night is not None]
    drank = [d.water for d in days if d.water is not None]
    sessions = [x for d in days for x in d.workouts]
    title = GOAL_TITLES[person.goal]
    if not (sessions or slept or drank or meal_days):
        return WeekEval(state='ok', empty=True, goal=person.goal, goal_title=title)

    # Strength days and muscle groups (the latter only when there is a gym session).
    gym_days = sum(1 for d in days if any(x.sport == GYM for x in d.workouts))
    s_miss = max(STRENGTH_DAYS_MIN - gym_days, 0)
    strength = Row('strength', 'Tập sức mạnh', WARN if s_miss else OK,
                   f'Thiếu {s_miss} ngày' if s_miss else 'Đủ', D(s_miss), icon='bi-lightning-charge')
    counts = {}
    for x in sessions:
        if x.sport == GYM:
            for m in x.muscles:
                counts[m] = counts.get(m, 0) + 1
    short = [(MUSCLE_LABEL[k], MUSCLE_SESSIONS_MIN - counts.get(k, 0)) for k in MAJOR_MUSCLES
             if counts.get(k, 0) < MUSCLE_SESSIONS_MIN]
    muscles = None
    if gym_days:
        muscles = Row('muscles', 'Nhóm cơ', WARN if short else OK, f'{len(short)} nhóm chưa đủ' if short else 'Đủ',
                      D(len(short)), icon='bi-activity',
                      items=tuple(f'{n.capitalize()}: Thiếu {m} buổi' for n, m in short))

    # Activity outside the gym (intensity unknown, so only minutes).
    other = sum(x.minutes for x in sessions if x.sport != GYM)
    o_miss = max(OTHER_MINUTES_MIN - other, 0)
    other_row = Row('other', 'Vận động', WARN if o_miss else OK, f'Thiếu {o_miss} phút' if o_miss else 'Đủ',
                    D(o_miss), True, 'bi-bicycle')

    # Sleep and water: mean over the logged days only.
    if slept:
        avg = _mean(slept)
        gap = _ceil(SLEEP_MIN - avg, 1) if avg < SLEEP_MIN else ZERO
        sleep_row = Row('sleep', 'Giấc ngủ', WARN if gap else OK, f'Thiếu {fix1(gap)} giờ' if gap else 'Đủ', gap,
                        icon='bi-moon-stars', meta=f'{len(slept)}/7 ngày')
    else:
        sleep_row = Row('sleep', 'Giấc ngủ', NONE, NO_DATA, icon='bi-moon-stars')
    base = WATER_BASE[person.sex]
    if drank:
        avg = _mean(drank)
        gap = _ceil(base - avg, 1) if avg < base else ZERO
        water_row = Row('water', 'Nước', WARN if gap else OK, f'Thiếu {fix1(gap)} L' if gap else 'Đủ', gap,
                        icon='bi-droplet-half', meta=f'{len(drank)}/7 ngày')
    else:
        water_row = Row('water', 'Nước', NONE, NO_DATA, icon='bi-droplet-half')

    # Nutrition: kcal and protein per logged day.
    n = len(meal_days)
    kcal_avg = _mean(m.kcal for m in meal_days)
    prot_avg = _mean(m.protein for m in meal_days)
    kcal_row = _kcal_row('kcal', kcal_avg, person.kcal_target)
    prot_row = _protein_week(prot_avg, w, PROTEIN_LOW, PROTEIN_HIGH)
    if n:
        nutrition = Row('nutrition', 'Dinh dưỡng', _combine(kcal_row, prot_row),
                        'Đủ' if _combine(kcal_row, prot_row) == OK else '', icon='bi-egg-fried',
                        items=(f'Kcal: {kcal_row.text}', f'Protein: {prot_row.text}'), meta=f'{n}/7 ngày')
    else:
        nutrition = Row('nutrition', 'Dinh dưỡng', NONE, NO_DATA, icon='bi-egg-fried')

    rows = [strength] + ([muscles] if muscles else []) + [other_row, sleep_row, water_row, nutrition]

    # Tips: sleep, water, protein, kcal, strength, muscles, other.
    tips = []
    if sleep_row.status == WARN:
        tips.append(f'Ngủ thêm khoảng {fix1(sleep_row.value)} giờ mỗi đêm.')
    if water_row.status == WARN:
        tips.append(f'Uống thêm khoảng {fix1(water_row.value)} L nước mỗi ngày.')
    if n and prot_row.status == WARN:
        verb = 'Bổ sung thêm' if prot_row.text.startswith('Thiếu') else 'Giảm bớt'
        tips.append(f'{verb} khoảng {num(prot_row.value, 0)} g protein mỗi ngày.')
    if n and kcal_row.status == WARN:
        verb = 'Ăn thêm' if kcal_row.text.startswith('Thiếu') else 'Ăn bớt'
        tips.append(f'{verb} khoảng {_thousands(kcal_row.value)} kcal mỗi ngày.')
    if s_miss:
        tips.append(f'Tập sức mạnh thêm {s_miss} ngày.')
    if short:
        names = [nm for nm, _ in short]
        more = f' và {len(names) - 3} nhóm khác' if len(names) > 3 else ''
        tips.append(f"Tập thêm cho: {', '.join(names[:3])}{more}.")
    if o_miss:
        tips.append(f'Vận động thêm khoảng {o_miss} phút ngoài gym.')
    status, headline, ok_count, total = _summary(rows, 'Tuần này các chỉ số đều ổn.')
    tips = tuple(tips[:MAX_TIPS]) or (('Tuần này các chỉ số đều ổn.',) if status == OK
                                      else ('Chưa đủ dữ liệu để gợi ý.',))

    roadmap = _roadmap(person, kcal_avg, prot_avg, gym_days, strength, muscles, other_row, sleep_row,
                       kcal_row, n)
    return WeekEval('ok', False, tuple(rows), tips, status, headline, ok_count, total, person.goal, title,
                    tuple(roadmap))


def _rm(key, label, status, text=''):
    return Row(key, label, status, text)


def _roadmap(person, kcal_avg, prot_avg, gym_days, strength, muscles, other_row, sleep_row, kcal_row, n):
    """Goal checklist (not a training plan): short labels with a check mark and, when
    it can be computed from the week, the gap. Status none when it cannot."""
    w = person.weight_kg
    goal = person.goal
    avg_kcal = kcal_avg if n else None

    def protein(low, high=None):
        row = _protein_week(prot_avg if n else None, w, low, high)
        return _rm('r_protein', 'Đủ protein', row.status, row.text)

    if goal == 'lose':
        if n:
            deficit = person.tdee - avg_kcal
            over = max(deficit - LOSE_DEFICIT_MAX, ZERO)
            deficit_row = _rm('r_deficit', 'Thâm hụt vừa phải', WARN if over else OK,
                              f'Vượt {_thousands(over, ROUND_CEILING)} kcal' if over else 'Đủ')
        else:
            deficit_row = _rm('r_deficit', 'Thâm hụt vừa phải', NONE, NO_DATA)
        return [_rm('r_strength', 'Giữ tập sức mạnh', strength.status, strength.text),
                protein(LOSE_PROTEIN_MIN), deficit_row,
                _rm('r_pace', 'Giảm cân từ từ, an toàn', NONE, 'Chưa đo được')]
    if goal == 'gain':
        if n:
            lo = person.tdee * GAIN_SURPLUS_PCT[0] / D(100)
            hi = person.tdee * GAIN_SURPLUS_PCT[1] / D(100)
            kind, gap = _band(avg_kcal - person.tdee, lo, hi)
            surplus = _rm('r_surplus', 'Dư năng lượng vừa phải',
                          OK if kind == 'ok' else WARN,
                          'Đủ' if kind == 'ok' else f"{'Thiếu' if kind == 'low' else 'Vượt'} "
                          f'{_thousands(gap, ROUND_CEILING)} kcal')
        else:
            surplus = _rm('r_surplus', 'Dư năng lượng vừa phải', NONE, NO_DATA)
        m = _rm('r_muscles', 'Mỗi nhóm cơ đủ buổi', muscles.status if muscles else WARN,
                muscles.text if muscles else 'Chưa có buổi gym')
        return [protein(*GAIN_PROTEIN), surplus, m, _rm('r_sleep', 'Ngủ đủ', sleep_row.status, sleep_row.text)]
    return [_rm('r_move', 'Đủ vận động trong tuần', _combine(strength, other_row),
                'Đủ' if _combine(strength, other_row) == OK else ''),
            protein(PROTEIN_LOW, PROTEIN_HIGH), _rm('r_kcal', 'Kcal gần mục tiêu', kcal_row.status, kcal_row.text)]
