from django.urls import path

from . import views, views_foods

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('profile/', views.profile, name='profile'),
    path('foods/', views.food_list, name='food_list'),
    path('foods/new/', views_foods.food_create, name='food_create'),
    path('foods/<int:pk>/', views.food_detail, name='food_detail'),
    path('foods/<int:pk>/edit/', views_foods.food_edit, name='food_edit'),
    path('foods/<int:pk>/delete/', views_foods.food_delete, name='food_delete'),
]
