from django.contrib import admin

from core.models import (Announcement, Campus, Category, Favorite,
                         OperationLog, SystemConfig)


@admin.register(Campus)
class CampusAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'address', 'is_active', 'sort')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'scope', 'parent', 'sort', 'is_active')
    list_filter = ('scope', 'is_active')


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'is_active', 'start_at', 'end_at')


@admin.register(SystemConfig)
class SystemConfigAdmin(admin.ModelAdmin):
    list_display = ('key', 'value', 'description')


@admin.register(OperationLog)
class OperationLogAdmin(admin.ModelAdmin):
    list_display = ('actor', 'action', 'target_type', 'target_id', 'ip', 'created_at')
    list_filter = ('target_type',)
    search_fields = ('action', 'target_id', 'actor__username')
    readonly_fields = ('actor', 'action', 'target_type', 'target_id', 'before', 'after',
                       'ip', 'ua', 'created_at')


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ('user', 'target_type', 'target_id', 'created_at')
