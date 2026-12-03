from django import template

from tracker.services import nutrition

register = template.Library()


@register.filter
def round1(value):
    """Display rounding to 1 decimal (Decimal), see services.nutrition.round1."""
    return nutrition.round1(value)
