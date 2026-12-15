"""页面路由：一个 URL 对应一个视图、一个模板"""
from django.urls import path

from . import views

urlpatterns = [
    # 首页 / 看板
    path('', views.dashboard, name='dashboard'),

    # 登录注册
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),

    # 失物招领
    path('items/', views.items_list, name='items'),
    path('items/<str:iid>/', views.item_detail, name='item_detail'),
    path('items/<str:iid>/claim/', views.claim_create, name='claim_create'),

    # 认领
    path('claims/mine/', views.claims_mine, name='claims_mine'),
    path('claims/<str:cid>/action/', views.claim_action, name='claim_action'),

    # 二手市集
    path('goods/', views.goods_list, name='goods'),
    path('goods/<str:gid>/', views.goods_detail, name='goods_detail'),
    path('goods/<str:gid>/order/', views.order_create, name='order_create'),

    # 订单
    path('orders/mine/', views.orders_mine, name='orders_mine'),
    path('orders/<str:oid>/action/', views.order_action, name='order_action'),

    # 发布
    path('publish/', views.publish, name='publish'),
    path('publish/item/', views.publish_item, name='publish_item'),
    path('publish/goods/', views.publish_goods, name='publish_goods'),

    # 我的发布
    path('my/posts/', views.my_posts, name='my_posts'),
    path('my/posts/<str:kind>/<str:cid>/close/', views.post_close, name='post_close'),

    # 通知 / 举报
    path('notifications/', views.notifications, name='notifications'),
    path('notifications/read/', views.notifications_read, name='notifications_read'),
    path('reports/new/', views.report_create, name='report_create'),

    # 后台管理（区别于 /admin/ 系统后台）
    path('manage/reports/', views.admin_reports, name='admin_reports'),
    path('manage/reports/<str:rid>/handle/', views.admin_report_handle, name='admin_report_handle'),
    path('manage/content/', views.admin_content, name='admin_content'),
    path('manage/content/<str:kind>/<str:cid>/action/', views.admin_content_action,
         name='admin_content_action'),
    path('manage/users/', views.admin_users, name='admin_users'),
    path('manage/users/<str:uid>/ban/', views.admin_ban, name='admin_ban'),
]
