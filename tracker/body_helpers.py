"""Glue between BodyProfile and services.body (kept out of views to avoid import cycles)."""
from datetime import date

from .models import BodyProfile
from .services import body, nutrition


def metrics_for_user(user, on_day=None):
    """BodyMetrics from the user's CURRENT profile (no weight history is stored),
    or None when there is no profile. Always filtered by user."""
    profile = BodyProfile.objects.filter(user=user).first()
    return metrics_for_profile(profile, on_day)


def metrics_for_profile(profile, on_day=None):
    if profile is None:
        return None
    age = nutrition.age_on(profile.birth_date, on_day or date.today())
    return body.body_metrics(profile.sex, age, profile.weight_kg, profile.height_cm)
