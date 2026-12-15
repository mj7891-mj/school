from django.urls import path

from lostfound import views

urlpatterns = [
    path('lost-found/', views.item_list, name='item_list'),
    path('lost-found/new/', views.item_create, name='item_create'),
    path('lost-found/<int:pk>/', views.item_detail, name='item_detail'),
    path('lost-found/<int:pk>/edit/', views.item_edit, name='item_edit'),
    path('lost-found/<int:pk>/close/', views.item_close, name='item_close'),
    path('lost-found/<int:pk>/claim/', views.claim_create, name='claim_create'),

    path('my/items/', views.my_items, name='my_items'),
    path('my/claims/', views.my_claims, name='my_claims'),
    path('claims/<int:pk>/', views.claim_detail, name='claim_detail'),
    path('claims/<int:pk>/review/', views.claim_review, name='claim_review'),
    path('claims/<int:pk>/withdraw/', views.claim_withdraw, name='claim_withdraw'),
    path('claims/<int:pk>/handover/', views.claim_handover, name='claim_handover'),
]
