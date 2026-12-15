from django.urls import path

from accounts import views

urlpatterns = [
    path('accounts/login/', views.login_view, name='login'),
    path('accounts/register/', views.register_view, name='register'),
    path('accounts/logout/', views.logout_view, name='logout'),
    path('accounts/password-reset/', views.password_reset_view, name='password_reset'),
    path('accounts/verify/', views.verify_view, name='verify'),
    path('accounts/profile/edit/', views.profile_edit, name='profile_edit'),
    path('accounts/security/', views.security_view, name='security'),
    path('users/<int:pk>/', views.user_detail, name='user_detail'),
]
