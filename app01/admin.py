"""Django 后台管理：便于课程演示时直接查看/维护数据"""
from django.contrib import admin

from .models import (AuthToken, Claim, Goods, Item, Notification, Order,
                     Report, User)


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'role', 'campus', 'banned', 'created_at')
    list_filter = ('role', 'banned', 'campus')
    search_fields = ('id', 'name')


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'type', 'category', 'campus', 'status',
                    'owner', 'views', 'created_at')
    list_filter = ('type', 'status', 'category', 'campus')
    search_fields = ('title', 'description', 'place')


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ('id', 'item', 'applicant', 'status', 'created_at')
    list_filter = ('status',)


@admin.register(Goods)
class GoodsAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'category', 'price', 'condition', 'status',
                    'owner', 'views', 'created_at')
    list_filter = ('status', 'category', 'condition', 'campus')
    search_fields = ('title', 'description')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'goods', 'buyer', 'seller', 'price', 'status', 'created_at')
    list_filter = ('status',)


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('id', 'target_type', 'target_id', 'reporter', 'reason',
                    'status', 'created_at')
    list_filter = ('status', 'reason')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'text', 'kind', 'read', 'created_at')
    list_filter = ('kind', 'read')


@admin.register(AuthToken)
class AuthTokenAdmin(admin.ModelAdmin):
    list_display = ('key', 'user', 'created_at')
