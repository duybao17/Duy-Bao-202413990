"""Recovery data (sleep, water, workouts): validation and weekly summary.

Pure Python, Decimal only, no Django imports. Phase 1 only RECORDS and sums
data; it does not judge it (no thresholds, no advice).

Conventions:
  - A week is Monday..Sunday and always has 7 entries (same as services.stats).
  - A day is "sleep logged" / "water logged" only when a record exists. A day
    without a record is NOT 0 hours / 0 litres.
  - Averages of sleep and water divide ONLY by the number of days that have a
    record. A day with no workout session is a rest day ("Nghỉ"); no record is
    stored for it.
  - Sport and muscle-group keys are stable ASCII strings stored in the
    database; the Vietnamese labels are for display only.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .stats import week_start  # noqa: F401  (re-exported: Monday of a week)

ZERO = Decimal('0')
TENTH = Decimal('0.1')
HUNDREDTH = Decimal('0.01')

# Allowed ranges (inclusive).
NIGHT_MAX = Decimal('16')
NAP_MAX = Decimal('6')
WATER_MAX = Decimal('10')
MIN_MINUTES, MAX_MINUTES = 5, 480

SLOTS = [('morning', 'Sáng'), ('afternoon', 'Chiều'), ('evening', 'Tối')]
SPORTS = [
    ('gym', 'Gym'), ('football', 'Bóng đá'), ('basketball', 'Bóng rổ'), ('badminton', 'Cầu lông'),
    ('swimming', 'Bơi'), ('running', 'Chạy bộ'), ('cycling', 'Đạp xe'), ('pickleball', 'Pickleball'),
]
MUSCLES = [
    ('chest', 'ngực'), ('back', 'lưng'), ('shoulders', 'vai'), ('biceps', 'tay trước'),
    ('triceps', 'tay sau'), ('forearms', 'cẳng tay'), ('quads', 'đùi trước'),
    ('hamstrings', 'đùi sau'), ('glutes', 'mông'), ('calves', 'bắp chân'), ('abs', 'bụng'),
]
GYM = 'gym'
SLOT_LABEL, SPORT_LABEL, MUSCLE_LABEL = dict(SLOTS), dict(SPORTS), dict(MUSCLES)
SLOT_ORDER = {k: i for i, (k, _) in enumerate(SLOTS)}
MUSCLE_ORDER = {k: i for i, (k, _) in enumerate(MUSCLES)}


# ---------------------------------------------------------------- validation
def _in_range(value, low, high, what):
    if value is None or not (low <= value <= high):
        raise ValueError(f'{what} phải trong khoảng {low} đến {high}.')


def check_sleep(night_hours, nap_hours) -> None:
    """Raise ValueError when night sleep is outside 0-16 h or a nap outside 0-6 h."""
    _in_range(night_hours, ZERO, NIGHT_MAX, 'Giờ ngủ tối')
    _in_range(nap_hours, ZERO, NAP_MAX, 'Giờ ngủ trưa')


def check_water(liters) -> None:
    """Raise ValueError when water is outside 0-10 L."""
    _in_range(liters, ZERO, WATER_MAX, 'Lượng nước')


def clean_muscles(sport, muscles) -> list:
    """Validate a workout and return the muscle groups to store.

    Gym needs at least one known muscle group; unknown keys are rejected. Any
    other sport must not keep muscle groups, so they are dropped ([]). Returned
    keys are de-duplicated and in the fixed MUSCLES order.
    """
    if sport not in SPORT_LABEL:
        raise ValueError('Môn tập không hợp lệ.')
    if sport != GYM:
        return []
    chosen = set(muscles or [])
    if not chosen:
        raise ValueError('Tập gym cần chọn ít nhất một nhóm cơ.')
    if not chosen <= set(MUSCLE_LABEL):
        raise ValueError('Nhóm cơ không hợp lệ.')
    return sorted(chosen, key=MUSCLE_ORDER.get)


def check_workout(slot, sport, muscles, minutes) -> list:
    """Full workout validation; returns the muscle list to store."""
    if slot not in SLOT_LABEL:
        raise ValueError('Buổi tập không hợp lệ.')
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not MIN_MINUTES <= minutes <= MAX_MINUTES:
        raise ValueError(f'Thời lượng phải từ {MIN_MINUTES} đến {MAX_MINUTES} phút.')
    return clean_muscles(sport, muscles)


# ------------------------------------------------------------------- display
def describe_workout(slot, sport, muscles, minutes) -> str:
    """E.g. 'Sáng: Gym (ngực, vai, tay sau) 60 phút'."""
    name = SPORT_LABEL.get(sport, sport)
    names = [MUSCLE_LABEL[m] for m in sorted(muscles or [], key=lambda k: MUSCLE_ORDER.get(k, 99))
             if m in MUSCLE_LABEL]
    if names:
        name += f" ({', '.join(names)})"
    return f'{SLOT_LABEL.get(slot, slot)}: {name} {minutes} phút'


# ------------------------------------------------------------------- weekly
@dataclass(frozen=True)
class WorkoutItem:
    slot: str
    sport: str
    muscles: tuple
    minutes: int
    pk: int | None = None

    @property
    def text(self) -> str:
        return describe_workout(self.slot, self.sport, self.muscles, self.minutes)


@dataclass(frozen=True)
class WellnessDay:
    day: date
    night: Decimal | None = None   # None = no sleep record
    nap: Decimal | None = None
    water: Decimal | None = None   # None = no water record
    workouts: tuple = ()

    @property
    def sleep_logged(self) -> bool:
        return self.night is not None

    @property
    def water_logged(self) -> bool:
        return self.water is not None

    @property
    def rest(self) -> bool:
        return not self.workouts

    @property
    def sleep_total(self) -> Decimal | None:
        return None if self.night is None else self.night + (self.nap or ZERO)

    @property
    def minutes(self) -> int:
        return sum(w.minutes for w in self.workouts)


def build_week(start: date, sleep: dict, water: dict, workouts) -> list:
    """7 WellnessDay from `start`.

    sleep: date -> object with night_hours, nap_hours
    water: date -> object with liters
    workouts: iterable of objects with date, slot, sport, muscle_groups,
    duration_minutes (and optionally pk); sorted here by slot, then input order.
    """
    by_day = {}
    for w in workouts:
        by_day.setdefault(w.date, []).append(WorkoutItem(
            w.slot, w.sport, tuple(w.muscle_groups or ()), w.duration_minutes, getattr(w, 'pk', None)))
    out = []
    for i in range(7):
        d = start + timedelta(days=i)
        s, wa = sleep.get(d), water.get(d)
        items = sorted(by_day.get(d, []), key=lambda x: SLOT_ORDER.get(x.slot, 99))  # stable
        out.append(WellnessDay(
            d, None if s is None else s.night_hours, None if s is None else s.nap_hours,
            None if wa is None else wa.liters, tuple(items)))
    return out


@dataclass(frozen=True)
class WeekSummary:
    training_days: int = 0
    sessions: int = 0
    total_minutes: int = 0
    sleep_days: int = 0
    water_days: int = 0
    avg_night: Decimal | None = None   # None when no day has a sleep record
    avg_nap: Decimal | None = None
    avg_sleep_total: Decimal | None = None
    avg_water: Decimal | None = None
    muscle_sessions: list = field(default_factory=list)  # [(key, label, sessions)] in MUSCLES order


def _mean(values, quantum):
    values = list(values)
    if not values:
        return None
    return (sum(values, ZERO) / Decimal(len(values))).quantize(quantum, rounding=ROUND_HALF_UP)


def summarize_week(days) -> WeekSummary:
    """Totals and means for a week. Sleep/water means use only days that have a
    record; muscle_sessions counts, per muscle group, the sessions that trained it."""
    slept = [d for d in days if d.sleep_logged]
    drank = [d for d in days if d.water_logged]
    counts = {}
    for d in days:
        for w in d.workouts:
            for m in w.muscles:
                counts[m] = counts.get(m, 0) + 1
    return WeekSummary(
        training_days=sum(1 for d in days if not d.rest),
        sessions=sum(len(d.workouts) for d in days),
        total_minutes=sum(d.minutes for d in days),
        sleep_days=len(slept), water_days=len(drank),
        avg_night=_mean((d.night for d in slept), TENTH),
        avg_nap=_mean((d.nap or ZERO for d in slept), TENTH),
        avg_sleep_total=_mean((d.sleep_total for d in slept), TENTH),
        avg_water=_mean((d.water for d in drank), HUNDREDTH),
        muscle_sessions=[(k, MUSCLE_LABEL[k], counts[k]) for k, _ in MUSCLES if k in counts],
    )
