"""Evaluation page (recovery phase 2): judges a day or a week from the recovery
records and the meal diary. Read-only; every query is scoped to request.user."""
from datetime import date, timedelta
from urllib.parse import urlencode

from django.shortcuts import render
from django.urls import reverse

from .models import BodyProfile
from .services import nutrition, recovery_rules as rules, wellness
from .views_meals import parse_day
from .views_recovery import _clamp, week_data
from .views_stats import daily_totals


def evaluation_url(mode, day):
    return f"{reverse('evaluation')}?{urlencode({'mode': mode, 'date': day.isoformat()})}"


def _person(user, day):
    """Person for the rules, or None without a body profile. Age is taken on the
    viewed day."""
    body = BodyProfile.objects.filter(user=user).first()
    if body is None:
        return None
    age = nutrition.age_on(body.birth_date, day)
    t = nutrition.calc_targets(body.sex, body.weight_kg, body.height_cm, age, body.activity_level, body.goal)
    return rules.Person(body.sex, body.weight_kg, age, body.goal, t.bmr, t.tdee, t.kcal)


def evaluation(request):
    day = _clamp(parse_day(request.GET.get('date')))
    mode = 'week' if request.GET.get('mode') == 'week' else 'day'
    user = request.user
    person = _person(user, day)
    ctx = {'mode': mode, 'day': day, 'today': date.today(),
           'day_url': evaluation_url('day', day), 'week_url': evaluation_url('week', day),
           'now_url': evaluation_url(mode, date.today()),
           'record_url': f"{reverse('recovery')}?{urlencode({'mode': mode, 'date': day.isoformat()})}"}
    if mode == 'week':
        start = wellness.week_start(day)
        days = week_data(user, start)
        meals = daily_totals(user, start, start + timedelta(days=6))
        ctx.update(start=start, end=start + timedelta(days=6),
                   prev_url=evaluation_url('week', day - timedelta(days=7)),
                   next_url=evaluation_url('week', day + timedelta(days=7)),
                   ev=rules.evaluate_week(person, days, meals))
    else:
        days = week_data(user, day - timedelta(days=1))  # [yesterday, day, ...]
        ctx.update(prev_url=evaluation_url('day', day - timedelta(days=1)),
                   next_url=evaluation_url('day', day + timedelta(days=1)),
                   ev=rules.evaluate_day(person, days[1], days[0], daily_totals(user, day, day).get(day)))
    return render(request, 'tracker/evaluation.html', ctx)
