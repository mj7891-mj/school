"""交易订单：订单、状态日志与模拟支付记录。"""
from django.conf import settings
from django.db import models
from django.utils import timezone

from market.models import Product


class Order(models.Model):
    STATUS_CHOICES = [
        ('pending', '待确认'),
        ('awaiting_trade', '待交易'),
        ('trading', '交易中'),
        ('completed', '已完成'),
        ('cancelled', '已取消'),
        ('closed', '已关闭'),
    ]
    TRADE_METHOD_CHOICES = [
        ('meetup', '线下面交'),
        ('express', '校内代送'),
    ]

    order_no = models.CharField('订单号', max_length=32, unique=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='orders',
                                verbose_name='商品')
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name='buy_orders', verbose_name='买家')
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                               related_name='sell_orders', verbose_name='卖家')
    amount = models.DecimalField('成交金额', max_digits=10, decimal_places=2)
    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES, default='pending')
    trade_method = models.CharField('交易方式', max_length=12, choices=TRADE_METHOD_CHOICES,
                                    default='meetup')
    trade_location = models.CharField('交易地点', max_length=80, blank=True, default='')
    trade_time = models.CharField('期望交易时间', max_length=60, blank=True, default='')
    remark = models.CharField('买家备注', max_length=200, blank=True, default='')
    cancel_reason = models.CharField('取消原因', max_length=200, blank=True, default='')
    confirmed_at = models.DateTimeField('卖家确认时间', null=True, blank=True)
    delivered_at = models.DateTimeField('卖家交付时间', null=True, blank=True)
    completed_at = models.DateTimeField('完成时间', null=True, blank=True)
    closed_at = models.DateTimeField('关闭时间', null=True, blank=True)
    created_at = models.DateTimeField('下单时间', default=timezone.now)
    updated_at = models.DateTimeField('更新时间', default=timezone.now)

    class Meta:
        db_table = 'od_order'
        verbose_name = verbose_name_plural = '订单'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['buyer', 'status'], name='idx_order_buyer_status'),
            models.Index(fields=['seller', 'status'], name='idx_order_seller_status'),
            models.Index(fields=['created_at'], name='idx_order_created'),
        ]

    def __str__(self):
        return '%s %s' % (self.order_no, self.product.title)

    @property
    def status_pill(self):
        return {
            'pending': 'pending', 'awaiting_trade': 'awaiting',
            'trading': 'trading', 'completed': 'completed',
            'cancelled': 'cancelled', 'closed': 'closed',
        }.get(self.status, 'neutral')

    @property
    def is_active(self):
        return self.status in ('pending', 'awaiting_trade', 'trading')

    def can_buyer_cancel(self):
        return self.status in ('pending', 'awaiting_trade')

    def can_seller_cancel(self):
        return self.status == 'pending'


class OrderLog(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='logs',
                              verbose_name='订单')
    from_status = models.CharField('原状态', max_length=16, blank=True, default='')
    to_status = models.CharField('新状态', max_length=16, blank=True, default='')
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                 blank=True, related_name='order_logs', verbose_name='操作人')
    role = models.CharField('操作角色', max_length=20, blank=True, default='')
    remark = models.CharField('备注', max_length=200, blank=True, default='')
    created_at = models.DateTimeField('时间', default=timezone.now)

    class Meta:
        db_table = 'od_order_log'
        verbose_name = verbose_name_plural = '订单日志'
        ordering = ['created_at']
        indexes = [models.Index(fields=['order', 'created_at'], name='idx_order_log_order')]

    def __str__(self):
        return '%s %s→%s' % (self.order.order_no, self.from_status, self.to_status)


class PaymentRecord(models.Model):
    """模拟支付记录：首版不接真实支付通道。"""
    METHOD_CHOICES = [('mock', '模拟支付'), ('cash', '线下面交')]
    STATUS_CHOICES = [
        ('unpaid', '待支付'),
        ('paid', '已支付'),
        ('refunded', '已退款'),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='payments',
                              verbose_name='订单')
    method = models.CharField('支付方式', max_length=10, choices=METHOD_CHOICES, default='mock')
    amount = models.DecimalField('金额', max_digits=10, decimal_places=2)
    status = models.CharField('状态', max_length=10, choices=STATUS_CHOICES, default='unpaid')
    transaction_no = models.CharField('交易号', max_length=40, unique=True)
    paid_at = models.DateTimeField('支付时间', null=True, blank=True)

    class Meta:
        db_table = 'od_payment'
        verbose_name = verbose_name_plural = '支付记录'
        ordering = ['-id']
        indexes = [models.Index(fields=['order'], name='idx_payment_order')]

    def __str__(self):
        return '%s %s' % (self.transaction_no, self.get_status_display())
