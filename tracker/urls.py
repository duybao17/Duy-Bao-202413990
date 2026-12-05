from django.urls import path

from . import views, views_foods, views_body, views_meals, views_recovery, views_stats, views_evaluation

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('profile/', views.profile, name='profile'),
    path('foods/', views.food_list, name='food_list'),
    path('foods/new/', views_foods.food_create, name='food_create'),
    path('foods/<int:pk>/', views.food_detail, name='food_detail'),
    path('foods/<int:pk>/edit/', views_foods.food_edit, name='food_edit'),
    path('foods/<int:pk>/delete/', views_foods.food_delete, name='food_delete'),
    path('meals/', views_meals.meal_day, name='meal_day'),
    path('meals/add/', views_meals.meal_add_search, name='meal_add_search'),
    path('meals/add/<int:food_pk>/', views_meals.meal_add_food, name='meal_add_food'),
    path('meals/items/<int:pk>/edit/', views_meals.meal_item_edit, name='meal_item_edit'),
    path('meals/items/<int:pk>/delete/', views_meals.meal_item_delete, name='meal_item_delete'),
    path('metrics/', views_body.metrics_view, name='metrics'),
    path('recovery/', views_recovery.recovery, name='recovery'),
    path('evaluation/', views_evaluation.evaluation, name='evaluation'),
    path('recovery/sleep/', views_recovery.sleep_save, name='recovery_sleep_save'),
    path('recovery/sleep/delete/', views_recovery.sleep_delete, name='recovery_sleep_delete'),
    path('recovery/water/', views_recovery.water_save, name='recovery_water_save'),
    path('recovery/water/delete/', views_recovery.water_delete, name='recovery_water_delete'),
    path('recovery/workouts/add/', views_recovery.workout_add, name='recovery_workout_add'),
    path('recovery/workouts/<int:pk>/edit/', views_recovery.workout_edit, name='recovery_workout_edit'),
    path('recovery/workouts/<int:pk>/delete/', views_recovery.workout_delete, name='recovery_workout_delete'),
    path('stats/', views_stats.stats_view, name='stats'),
]
