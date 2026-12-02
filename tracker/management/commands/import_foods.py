"""Load the trimmed USDA SR Legacy dataset (data/*.csv) into the database.

    python manage.py import_foods [--foods PATH] [--units PATH] [--names PATH]

Safe to run again: foods are matched by (source='usda', external_id=fdc_id), so
re-running updates rows instead of duplicating them. Reads local files only.
"""
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tracker.models import Food, FoodUnit


def dec(value):
    """CSV text -> Decimal, or None when the source left it empty."""
    value = (value or '').strip()
    if value == '':
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        raise CommandError(f'Not a number: {value!r}')


class Command(BaseCommand):
    help = 'Import USDA SR Legacy foods, units and Vietnamese names from the CSV files in data/.'

    def add_arguments(self, parser):
        parser.add_argument('--foods', default=str(settings.BASE_DIR / 'data' / 'foods_sr_legacy.csv'))
        parser.add_argument('--units', default=str(settings.BASE_DIR / 'data' / 'food_units_sr_legacy.csv'))
        parser.add_argument('--names', default=str(settings.BASE_DIR / 'data' / 'food_names_vi.csv'),
                            help='Vietnamese names (fdc_id,name_vi); skipped if the file is missing.')

    def handle(self, *args, **opts):
        foods_path, units_path = Path(opts['foods']), Path(opts['units'])
        for p in (foods_path, units_path):
            if not p.exists():
                raise CommandError(f'File not found: {p}')

        names = {}
        names_path = Path(opts['names'])
        if names_path.exists():
            with open(names_path, encoding='utf-8', newline='') as f:
                names = {r['fdc_id']: r['name_vi'].strip() for r in csv.DictReader(f)}

        created = updated = 0
        with transaction.atomic():
            by_fdc = {}
            with open(foods_path, encoding='utf-8', newline='') as f:
                for r in csv.DictReader(f):
                    food, was_created = Food.objects.update_or_create(
                        source='usda', external_id=r['fdc_id'],
                        defaults=dict(
                            created_by=None,
                            name=r['description'],
                            name_vi=names.get(r['fdc_id'], ''),
                            category=r['category'],
                            state=r['state'] or 'other',
                            kcal_100g=dec(r['kcal']),
                            protein_100g=dec(r['protein_g']),
                            carb_100g=dec(r['carb_g']),
                            fat_100g=dec(r['fat_g']),
                            fiber_100g=dec(r['fiber_g']),
                            sugar_100g=dec(r['sugar_g']),
                            sodium_mg_100g=dec(r['sodium_mg']),
                        ),
                    )
                    by_fdc[r['fdc_id']] = food
                    created += was_created
                    updated += not was_created

            # Replace units of the imported foods so re-runs stay consistent.
            FoodUnit.objects.filter(food__in=by_fdc.values()).delete()
            units = []
            with open(units_path, encoding='utf-8', newline='') as f:
                for r in csv.DictReader(f):
                    food = by_fdc.get(r['fdc_id'])
                    if food is not None:
                        units.append(FoodUnit(food=food, name=r['unit_name'][:150],
                                              grams=dec(r['grams_per_unit'])))
            FoodUnit.objects.bulk_create(units)

        self.stdout.write(self.style.SUCCESS(
            f'Foods: {created} created, {updated} updated. Units: {len(units)}.'))
