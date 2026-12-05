"""Recovery log (health extension, phase 1): sleep, water, workouts by day, plus a
weekly overview. Every query is scoped to request.user."""
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms_recovery import SleepForm, WaterForm, WorkoutForm
from .models import SleepLog, WaterLog, WorkoutSession
from .services import wellness
from .views_meals import parse_day

MIN_DAY, MAX_DAY = date(1900, 1, 1), date(2100, 12, 31)  # keeps the prev/next arrows inside date's range


def _clamp(day):
    return min(max(day, MIN_DAY), MAX_DAY)


def recovery_url(mode, day):
    return f"{reverse('recovery')}?{urlencode({'mode': mode, 'date': day.isoformat()})}"


def _post_day(request):
    """Strict date from a POST body; None when missing or malformed."""
    try:
        return datetime.strptime(request.POST.get('date', ''), '%Y-%m-%d').date()
    except ValueError:
        return None


def week_data(user, start):
    """7 WellnessDay for the week starting at `start`: one query per data type
    over the date range (no per-day queries)."""
    end = start + timedelta(days=6)
    rng = {'user': user, 'date__range': (start, end)}
    sleep = {s.date: s for s in SleepLog.objects.filter(**rng)}
    water = {w.date: w for w in WaterLog.objects.filter(**rng)}
    return wellness.build_week(start, sleep, water, WorkoutSession.objects.filter(**rng))


# ------------------------------------------------------------------ pages
def recovery(request):
    day = _clamp(parse_day(request.GET.get('date')))
    if request.GET.get('mode') == 'week':
        return _week_page(request, day)
    return _day_page(request, day)


def _day_page(request, day, sleep_form=None, water_form=None, workout_form=None):
    user = request.user
    sleep = SleepLog.objects.filter(user=user, date=day).first()
    water = WaterLog.objects.filter(user=user, date=day).first()
    sessions = list(WorkoutSession.objects.filter(user=user, date=day))
    sessions.sort(key=lambda w: wellness.SLOT_ORDER[w.slot])  # stable: by slot, then id
    items = [(w, wellness.describe_workout(w.slot, w.sport, w.muscle_groups, w.duration_minutes))
             for w in sessions]
    if sleep_form is None:
        sleep_form = SleepForm(auto_id='sleep_%s', initial={
            'date': day, 'night_hours': sleep.night_hours if sleep else None,
            'nap_hours': sleep.nap_hours if sleep else 0})
    if water_form is None:
        water_form = WaterForm(auto_id='water_%s', initial={'date': day, 'liters': water.liters if water else None})
    if workout_form is None:
        workout_form = WorkoutForm(auto_id='workout_%s', initial={'date': day, 'duration_minutes': 60})
    return render(request, 'tracker/recovery_day.html', {
        'mode': 'day', 'day': day, 'today': date.today(), 'is_today': day == date.today(),
        'prev_url': recovery_url('day', day - timedelta(days=1)),
        'next_url': recovery_url('day', day + timedelta(days=1)),
        'now_url': recovery_url('day', date.today()),
        'day_url': recovery_url('day', day), 'week_url': recovery_url('week', day),
        'sleep': sleep, 'water': water, 'sleep_total': None if sleep is None else sleep.night_hours + sleep.nap_hours,
        'workouts': items, 'minutes': sum(w.duration_minutes for w in sessions),
        'sleep_form': sleep_form, 'water_form': water_form, 'workout_form': workout_form,
    })


def _week_page(request, day):
    start = wellness.week_start(day)
    days = week_data(request.user, start)
    summary = wellness.summarize_week(days)
    num = lambda v: None if v is None else float(v)  # noqa: E731 (chart data only)
    chart = {
        'labels': [d.day.strftime('%d/%m') for d in days],
        'night': [num(d.night) for d in days],
        'nap': [num(d.nap) for d in days],
        'water': [num(d.water) for d in days],
    }
    return render(request, 'tracker/recovery_week.html', {
        'mode': 'week', 'day': day, 'start': start, 'end': start + timedelta(days=6),
        'today': date.today(),
        'prev_url': recovery_url('week', day - timedelta(days=7)),
        'next_url': recovery_url('week', day + timedelta(days=7)),
        'now_url': recovery_url('week', date.today()),
        'day_url': recovery_url('day', day), 'week_url': recovery_url('week', day),
        'rows': [{'d': d, 'url': recovery_url('day', d.day)} for d in days],
        'summary': summary, 'chart': chart,
        'any_data': bool(summary.sessions or summary.sleep_days or summary.water_days),
    })


# ------------------------------------------------------------ sleep, water
@require_POST
def sleep_save(request):
    form = SleepForm(request.POST, auto_id='sleep_%s')
    if not form.is_valid():
        return _day_page(request, _post_day(request) or date.today(), sleep_form=form)
    cd = form.cleaned_data
    SleepLog.objects.update_or_create(
        user=request.user, date=cd['date'],
        defaults={'night_hours': cd['night_hours'], 'nap_hours': cd['nap_hours']})
    messages.success(request, 'Đã lưu giấc ngủ.')
    return redirect(recovery_url('day', cd['date']))


@require_POST
def sleep_delete(request):
    day = _post_day(request)
    if day is None:
        return redirect('recovery')
    SleepLog.objects.filter(user=request.user, date=day).delete()
    messages.success(request, 'Đã xóa giấc ngủ của ngày này.')
    return redirect(recovery_url('day', day))


@require_POST
def water_save(request):
    form = WaterForm(request.POST, auto_id='water_%s')
    if not form.is_valid():
        return _day_page(request, _post_day(request) or date.today(), water_form=form)
    cd = form.cleaned_data
    WaterLog.objects.update_or_create(
        user=request.user, date=cd['date'], defaults={'liters': cd['liters']})
    messages.success(request, 'Đã lưu lượng nước.')
    return redirect(recovery_url('day', cd['date']))


@require_POST
def water_delete(request):
    day = _post_day(request)
    if day is None:
        return redirect('recovery')
    WaterLog.objects.filter(user=request.user, date=day).delete()
    messages.success(request, 'Đã xóa lượng nước của ngày này.')
    return redirect(recovery_url('day', day))


# ---------------------------------------------------------------- workouts
def _workout_fields(cd):
    return {'slot': cd['slot'], 'sport': cd['sport'], 'muscle_groups': cd['muscle_groups'],
            'duration_minutes': cd['duration_minutes']}


@require_POST
def workout_add(request):
    form = WorkoutForm(request.POST, auto_id='workout_%s')
    if not form.is_valid():
        return _day_page(request, _post_day(request) or date.today(), workout_form=form)
    cd = form.cleaned_data
    WorkoutSession.objects.create(user=request.user, date=cd['date'], **_workout_fields(cd))
    messages.success(request, 'Đã thêm buổi tập.')
    return redirect(recovery_url('day', cd['date']))


def _own_workout(request, pk):
    return get_object_or_404(WorkoutSession, pk=pk, user=request.user)


def workout_edit(request, pk):
    w = _own_workout(request, pk)
    form = WorkoutForm(request.POST or None, initial={
        'date': w.date, 'slot': w.slot, 'sport': w.sport, 'muscle_groups': w.muscle_groups,
        'duration_minutes': w.duration_minutes})
    if request.method == 'POST' and form.is_valid():
        cd = form.cleaned_data  # the date stays that of the session
        for k, v in _workout_fields(cd).items():
            setattr(w, k, v)
        w.save()
        messages.success(request, 'Đã cập nhật buổi tập.')
        return redirect(recovery_url('day', w.date))
    return render(request, 'tracker/recovery_workout_form.html', {
        'form': form, 'workout': w, 'back': recovery_url('day', w.date)})


@require_POST
def workout_delete(request, pk):
    w = _own_workout(request, pk)
    day = w.date
    w.delete()
    messages.success(request, 'Đã xóa buổi tập.')
    return redirect(recovery_url('day', day))
