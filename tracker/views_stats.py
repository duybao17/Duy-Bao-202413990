"""Statistics page (F6). Every query is scoped to request.user and reads the
MealLogItem snapshot only (no join to Food)."""
from datetime import date, timedelta
from types import SimpleNamespace
from urllib.parse import urlencode

from django.db.models import Count, Sum
from django.shortcuts import render
from django.urls import reverse

from .body_helpers import metrics_for_user
from .models import MealLogItem
from .services import nutrition, stats
from .views_meals import _targets, parse_day


def daily_totals(user, start, end):
    """{date: totals} for days in [start, end] that have meal lines; one grouped
    query (no N+1)."""
    rows = (MealLogItem.objects
            .filter(meal__user=user, meal__date__range=(start, end))
            .order_by()  # drop the default ordering so GROUP BY is by date only
            .values('meal__date')
            .annotate(n=Count('id'), kcal=Sum('kcal'), protein=Sum('protein'),
                      carb=Sum('carb'), fat=Sum('fat')))
    return {r['meal__date']: SimpleNamespace(**r) for r in rows}


def _num(value):
    return float(nutrition.round1(value))


def _url(mode, day):
    return f"{reverse('stats')}?{urlencode({'mode': mode, 'date': day.isoformat()})}"


def stats_view(request):
    mode = 'day' if request.GET.get('mode') == 'day' else 'week'
    day = parse_day(request.GET.get('date'))
    t = _targets(request.user, date.today())
    start = stats.week_start(day) if mode == 'week' else day
    end = start + timedelta(days=6) if mode == 'week' else day
    days = stats.build_week(start, daily_totals(request.user, start, end)) if mode == 'week' \
        else stats.build_week(day, daily_totals(request.user, day, day))[:1]

    ctx = {
        'mode': mode, 'day': day, 'start': start, 'end': end, 'has_profile': t is not None,
        'targets': t, 'today': date.today(),
        'metrics': metrics_for_user(request.user),
        'step': 7 if mode == 'week' else 1,
        'prev_url': _url(mode, day - timedelta(days=7 if mode == 'week' else 1)),
        'next_url': _url(mode, day + timedelta(days=7 if mode == 'week' else 1)),
        'day_url': _url('day', day), 'week_url': _url('week', day),
        'now_url': _url(mode, date.today()),
    }
    if mode == 'day':
        s = days[0]
        ctx['stat'] = s
        ctx['pcts'] = stats.percents_of_targets(s, t) if t else None
        ctx['shares'] = stats.energy_shares(s.protein, s.carb, s.fat)
        ctx['chart'] = {'macro': [_num(s.protein), _num(s.carb), _num(s.fat)]}
    else:
        avg = stats.average(days)
        ctx['rows'] = [{'s': s, 'pcts': stats.percents_of_targets(s, t) if t and s.logged else None}
                       for s in days]
        ctx['logged_days'] = sum(1 for s in days if s.logged)
        ctx['avg'] = avg
        ctx['avg_pcts'] = stats.percents_of_targets(avg, t) if (avg and t) else None
        ctx['avg_shares'] = stats.energy_shares(avg.protein, avg.carb, avg.fat) if avg else None
        ctx['chart'] = {
            'labels': [s.day.strftime('%d/%m') for s in days],
            'kcal': [_num(s.kcal) for s in days],
            'target': _num(t.kcal) if t else None,
            'protein': [_num(s.protein) for s in days],
            'carb': [_num(s.carb) for s in days],
            'fat': [_num(s.fat) for s in days],
            'logged': [s.logged for s in days],
        }
    return render(request, 'tracker/stats.html', ctx)
