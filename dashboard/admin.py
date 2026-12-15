from django.contrib import admin

from dashboard.models import DailyStat


@admin.register(DailyStat)
class DailyStatAdmin(admin.ModelAdmin):
    list_display = ('date', 'campus', 'publish_count', 'claim_count', 'return_count',
                    'order_count', 'gmv', 'new_users', 'report_count')
    list_filter = ('date', 'campus')
