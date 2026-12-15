from django.urls import path

from orders import views

urlpatterns = [
    path('orders/create/<int:product_id>/', views.order_create, name='order_create'),
    path('my/orders/', views.order_list, name='order_list'),
    path('orders/<str:order_no>/', views.order_detail, name='order_detail'),
    path('orders/<str:order_no>/confirm/', views.order_confirm, name='order_confirm'),
    path('orders/<str:order_no>/cancel/', views.order_cancel, name='order_cancel'),
    path('orders/<str:order_no>/deliver/', views.order_deliver, name='order_deliver'),
    path('orders/<str:order_no>/complete/', views.order_complete, name='order_complete'),
    path('orders/<str:order_no>/review/', views.review_create, name='review_create'),
]
