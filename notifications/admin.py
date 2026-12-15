from django.contrib import admin

from notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'recipient', 'verb', 'is_read', 'created_at')
    list_filter = ('is_read', 'verb')
    search_fields = ('title', 'content', 'recipient__username')
