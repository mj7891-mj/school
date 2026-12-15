from django.contrib import admin

from moderation.models import Appeal, Report, ReportImage, SensitiveWord


class ReportImageInline(admin.TabularInline):
    model = ReportImage
    extra = 0


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('id', 'target_type', 'target_id', 'reason_type', 'reporter',
                    'status', 'result_action', 'created_at')
    list_filter = ('status', 'target_type', 'reason_type')
    inlines = [ReportImageInline]


@admin.register(Appeal)
class AppealAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'report', 'status', 'handler', 'created_at')
    list_filter = ('status',)


@admin.register(SensitiveWord)
class SensitiveWordAdmin(admin.ModelAdmin):
    list_display = ('word', 'level', 'is_active', 'created_at')
    list_filter = ('level', 'is_active')
