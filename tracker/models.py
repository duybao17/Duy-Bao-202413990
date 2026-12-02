from django.conf import settings
from django.db import models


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
