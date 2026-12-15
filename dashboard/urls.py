from django.urls import path

from dashboard import views

urlpatterns = [
    path('dashboard/', views.dashboard_overview, name='dashboard_overview'),
    path('dashboard/export/', views.dashboard_export, name='dashboard_export'),
]
