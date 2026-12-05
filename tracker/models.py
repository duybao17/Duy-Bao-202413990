from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from .services import categories, text, wellness


class BodyProfile(models.Model):
    SEX_CHOICES = [('M', 'Nam'), ('F', 'Nữ')]
    ACTIVITY_CHOICES = [
        ('sedentary', 'Ít vận động (x1,2)'),
        ('light', 'Nhẹ, 1-3 buổi/tuần (x1,375)'),
        ('moderate', 'Vừa, 3-5 buổi/tuần (x1,55)'),
        ('active', 'Nhiều, 6-7 buổi/tuần (x1,725)'),
        ('very_active', 'Rất nhiều, lao động nặng (x1,9)'),
    ]
    GOAL_CHOICES = [
        ('lose', 'Giảm mỡ'),
        ('maintain', 'Giữ cân'),
        ('gain', 'Tăng cơ'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile'
    )
    sex = models.CharField('Giới tính', max_length=1, choices=SEX_CHOICES)
    birth_date = models.DateField('Ngày sinh')
    height_cm = models.DecimalField('Chiều cao (cm)', max_digits=4, decimal_places=1)
    weight_kg = models.DecimalField('Cân nặng (kg)', max_digits=4, decimal_places=1)
    activity_level = models.CharField('Mức vận động', max_length=12, choices=ACTIVITY_CHOICES)
    goal = models.CharField('Mục tiêu', max_length=8, choices=GOAL_CHOICES)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Hồ sơ của {self.user}'


class Food(models.Model):
    """A food with nutrition values per 100 g.

    created_by empty = shared read-only food (e.g. imported from USDA);
    set = a food created by that user.
    """

    SOURCE_CHOICES = [('usda', 'USDA'), ('off', 'Open Food Facts'), ('manual', 'Tự tạo')]
    STATE_CHOICES = [('raw', 'Sống'), ('cooked', 'Chín'), ('other', 'Khác')]

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
        related_name='foods',
    )
    source = models.CharField(max_length=6, choices=SOURCE_CHOICES, default='manual')
    external_id = models.CharField(max_length=20, null=True, blank=True)  # e.g. USDA fdc_id
    name = models.CharField('Tên (gốc)', max_length=255)
    name_vi = models.CharField('Tên tiếng Việt', max_length=255, blank=True)
    # name + name_vi without accents, lower-case; filled by save() and used for search.
    search_key = models.CharField(max_length=520, blank=True, editable=False)
    category = models.CharField('Nhóm', max_length=100, blank=True)
    state = models.CharField('Trạng thái', max_length=6, choices=STATE_CHOICES, default='other')
    kcal_100g = models.DecimalField(max_digits=8, decimal_places=2)
    protein_100g = models.DecimalField(max_digits=8, decimal_places=2)
    carb_100g = models.DecimalField(max_digits=8, decimal_places=2)
    fat_100g = models.DecimalField(max_digits=8, decimal_places=2)
    # Optional: left empty when the source has no value (never filled with 0).
    fiber_100g = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    sugar_100g = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    sodium_mg_100g = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['source', 'external_id'], name='uniq_food_source_external'),
        ]

    def __str__(self):
        return self.display_name

    @property
    def category_display(self):
        return categories.category_vi(self.category)

    @property
    def display_name(self):
        """Vietnamese name when available, otherwise the original name."""
        return self.name_vi or self.name

    def save(self, *args, **kwargs):
        self.search_key = text.search_key(self.name_vi, self.name)
        # update_or_create() saves only the fields it was given; always include ours.
        if kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = {*kwargs['update_fields'], 'search_key'}
        super().save(*args, **kwargs)


class FoodUnit(models.Model):
    """A household unit of a food, e.g. '1 cup, chopped' = 128 g."""

    food = models.ForeignKey(Food, on_delete=models.CASCADE, related_name='units')
    name = models.CharField(max_length=150)
    grams = models.DecimalField('Gram mỗi đơn vị', max_digits=8, decimal_places=2)

    class Meta:
        ordering = ['food', 'name']

    def __str__(self):
        return f'{self.name} ({self.grams} g)'


class MealLog(models.Model):
    """One meal (breakfast, lunch, ...) of one user on one day."""

    MEAL_TYPES = [
        ('breakfast', 'Bữa sáng'),
        ('lunch', 'Bữa trưa'),
        ('dinner', 'Bữa tối'),
        ('snack', 'Bữa phụ'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='meal_logs'
    )
    date = models.DateField('Ngày')
    meal_type = models.CharField('Bữa', max_length=9, choices=MEAL_TYPES)

    class Meta:
        ordering = ['date', 'id']
        constraints = [
            models.UniqueConstraint(fields=['user', 'date', 'meal_type'], name='uniq_meal_user_date_type'),
        ]

    def __str__(self):
        return f'{self.get_meal_type_display()} {self.date}'


class MealLogItem(models.Model):
    """One food line of a meal.

    The nutrition columns are a SNAPSHOT taken when the line is saved, so editing
    or deleting the Food later does not change the history. Optional values
    (fiber, sugar, sodium) stay empty when the food had none; they are never 0.
    """

    meal = models.ForeignKey(MealLog, on_delete=models.CASCADE, related_name='items')
    food = models.ForeignKey(Food, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    food_name = models.CharField('Tên món (bản chụp)', max_length=255)
    food_unit = models.ForeignKey(FoodUnit, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    quantity = models.DecimalField('Số lượng nhập', max_digits=8, decimal_places=2)
    unit_name = models.CharField('Đơn vị nhập', max_length=150, default='g')  # 'g' or a FoodUnit name
    grams = models.DecimalField('Gram quy đổi', max_digits=9, decimal_places=2)
    kcal = models.DecimalField(max_digits=9, decimal_places=2)
    protein = models.DecimalField(max_digits=9, decimal_places=2)
    carb = models.DecimalField(max_digits=9, decimal_places=2)
    fat = models.DecimalField(max_digits=9, decimal_places=2)
    fiber = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    sugar = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    sodium_mg = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.food_name}: {self.quantity} {self.unit_name}'


# ---- Recovery data (health extension, phase 1): sleep, water, workouts ----
class SleepLog(models.Model):
    """Hours slept by one user on one day (night sleep and nap)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sleep_logs'
    )
    date = models.DateField('Ngày')
    night_hours = models.DecimalField('Ngủ tối (giờ)', max_digits=3, decimal_places=1)
    nap_hours = models.DecimalField('Ngủ trưa (giờ)', max_digits=2, decimal_places=1, default=0)

    class Meta:
        ordering = ['date']
        constraints = [
            models.UniqueConstraint(fields=['user', 'date'], name='uniq_sleep_user_date'),
        ]

    def __str__(self):
        return f'Giấc ngủ {self.date}: {self.night_hours} + {self.nap_hours} giờ'

    def clean(self):
        try:
            wellness.check_sleep(self.night_hours, self.nap_hours)
        except ValueError as e:
            raise ValidationError(str(e))


class WaterLog(models.Model):
    """Estimated water drunk by one user on one day, in litres."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='water_logs'
    )
    date = models.DateField('Ngày')
    liters = models.DecimalField('Nước uống (lít)', max_digits=4, decimal_places=2)

    class Meta:
        ordering = ['date']
        constraints = [
            models.UniqueConstraint(fields=['user', 'date'], name='uniq_water_user_date'),
        ]

    def __str__(self):
        return f'Nước {self.date}: {self.liters} L'

    def clean(self):
        try:
            wellness.check_water(self.liters)
        except ValueError as e:
            raise ValidationError(str(e))


class WorkoutSession(models.Model):
    """One workout of one user on one day. A day may have several sessions and a
    day without any is a rest day (no row). `sport` and `muscle_groups` hold the
    stable keys of services.wellness (muscle_groups only for gym)."""

    SLOT_CHOICES = wellness.SLOTS
    SPORT_CHOICES = wellness.SPORTS

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='workout_sessions'
    )
    date = models.DateField('Ngày')
    slot = models.CharField('Buổi', max_length=9, choices=SLOT_CHOICES)
    sport = models.CharField('Môn', max_length=10, choices=SPORT_CHOICES)
    muscle_groups = models.JSONField('Nhóm cơ', default=list, blank=True)
    duration_minutes = models.PositiveSmallIntegerField('Thời lượng (phút)')

    class Meta:
        ordering = ['date', 'id']
        indexes = [models.Index(fields=['user', 'date'], name='workout_user_date_idx')]

    def __str__(self):
        return wellness.describe_workout(self.slot, self.sport, self.muscle_groups, self.duration_minutes)

    def clean(self):
        try:
            self.muscle_groups = wellness.check_workout(
                self.slot, self.sport, self.muscle_groups, self.duration_minutes)
        except ValueError as e:
            raise ValidationError(str(e))
