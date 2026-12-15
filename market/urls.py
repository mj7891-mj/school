from django.urls import path

from market import views

urlpatterns = [
    path('market/', views.product_list, name='product_list'),
    path('market/new/', views.product_create, name='product_create'),
    path('market/<int:pk>/', views.product_detail, name='product_detail'),
    path('market/<int:pk>/edit/', views.product_edit, name='product_edit'),
    path('market/<int:pk>/shelf/', views.product_shelf, name='product_shelf'),
    path('market/<int:pk>/renew/', views.product_renew, name='product_renew'),
    path('my/products/', views.my_products, name='my_products'),
]
