from django.urls import path

from . import views, views_foods, views_body, views_meals, views_stats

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
    path('stats/', views_stats.stats_view, name='stats'),
]
