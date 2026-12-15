from django.contrib import admin

from orders.models import Order, OrderLog, PaymentRecord


class OrderLogInline(admin.TabularInline):
    model = OrderLog
    extra = 0
    readonly_fields = ('from_status', 'to_status', 'operator', 'role', 'remark', 'created_at')
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_no', 'product', 'buyer', 'seller', 'amount', 'status', 'created_at')
    list_filter = ('status', 'trade_method')
    search_fields = ('order_no', 'product__title', 'buyer__username', 'seller__username')
    inlines = [OrderLogInline]


@admin.register(PaymentRecord)
class PaymentRecordAdmin(admin.ModelAdmin):
    list_display = ('transaction_no', 'order', 'amount', 'method', 'status', 'paid_at')
    list_filter = ('status', 'method')
