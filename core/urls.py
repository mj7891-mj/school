from django.urls import path

from core import views

urlpatterns = [
    path('', views.home, name='home'),
    path('search/', views.global_search, name='global_search'),
    path('rules/', views.rules, name='rules'),
    path('my/favorites/', views.my_favorites, name='my_favorites'),
    path('favorites/toggle/', views.toggle_favorite, name='toggle_favorite'),
    path('healthz', views.healthz, name='healthz'),
]
