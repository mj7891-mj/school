"""订单状态机：下单、卖家确认、交付、完成、取消与超时关闭。

所有状态变更只能经由本模块，每次流转写 OrderLog 并通知对方。
"""
import random
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core.services import log_operation
from market.models import Product
from notifications.services import notify
from orders.models import Order, OrderLog, PaymentRecord


def _gen_order_no():
    while True:
        no = timezone.now().strftime('OD%Y%m%d%H%M%S') + '%04d' % random.randint(0, 9999)
        if not Order.objects.filter(order_no=no).exists():
            return no


def _log(order, from_status, to_status, operator, role, remark=''):
    return OrderLog.objects.create(
        order=order, from_status=from_status, to_status=to_status,
        operator=operator, role=role, remark=remark[:200],
    )


def _restore_product(product):
    if product.status in ('reserved', 'trading'):
        product.status = 'active'
        product.save(update_fields=['status', 'updated_at'])


def create_order(buyer, product, data, request=None):
    """原子下单：行锁 + 状态校验，避免并发重复成交（TC-031 / TC-032）。"""
    with transaction.atomic():
        product = Product.objects.select_for_update().get(pk=product.pk)
        if product.seller_id == buyer.pk:
            raise ValidationError('不能购买自己发布的商品')
        if product.status != 'active':
            raise ValidationError('该商品当前不可下单')
        if Order.objects.filter(product=product, buyer=buyer,
                                status__in=['pending', 'awaiting_trade', 'trading']).exists():
            raise ValidationError('你已有一个进行中的订单，请勿重复下单')
        if Order.objects.filter(product=product,
                                status__in=['awaiting_trade', 'trading']).exists():
            raise ValidationError('该商品已被其他同学预定')
        order = Order.objects.create(
            order_no=_gen_order_no(), product=product, buyer=buyer, seller=product.seller,
            amount=product.price, trade_method=data['trade_method'],
            trade_location=data.get('trade_location', ''), trade_time=data.get('trade_time', ''),
            remark=data.get('remark', ''),
        )
        PaymentRecord.objects.create(
            order=order, method='mock', amount=order.amount,
            transaction_no='PAY%s%s' % (order.order_no, random.randint(100, 999)),
            status='unpaid',
        )
        _log(order, '', 'pending', buyer, 'buyer', '买家提交订单')
        product.status = 'reserved'
        product.save(update_fields=['status', 'updated_at'])
        log_operation(buyer, '提交订单', 'order', order.pk, {}, {'status': 'pending'}, request)
        notify(product.seller, '收到新的订单',
               '%s 想购买《%s》，请在 24 小时内确认' % (buyer.display_name, product.title),
               '/orders/%s/' % order.order_no, verb='order', actor=buyer,
               target_type='order', target_id=order.order_no)
    return order


def confirm_order(order, seller, request=None):
    """卖家确认：待确认 → 待交易。"""
    with transaction.atomic():
        order = Order.objects.select_for_update().select_related('product', 'buyer').get(pk=order.pk)
        if order.seller_id != seller.pk:
            raise ValidationError('只有卖家可以确认订单')
        if order.status != 'pending':
            raise ValidationError('该订单当前状态不能确认')
        order.status = 'awaiting_trade'
        order.confirmed_at = timezone.now()
        order.save(update_fields=['status', 'confirmed_at', 'updated_at'])
        _log(order, 'pending', 'awaiting_trade', seller, 'seller', '卖家确认订单')
        log_operation(seller, '确认订单', 'order', order.pk, {'status': 'pending'},
                      {'status': 'awaiting_trade'}, request)
        notify(order.buyer, '卖家已确认订单',
               '《%s》等待线下交易，请与卖家约定时间地点' % order.product.title,
               '/orders/%s/' % order.order_no, verb='order', actor=seller)
    return order


def deliver_order(order, seller, request=None):
    """卖家点击已交付：待交易 → 交易中。"""
    with transaction.atomic():
        order = Order.objects.select_for_update().select_related('product', 'buyer').get(pk=order.pk)
        if order.seller_id != seller.pk:
            raise ValidationError('只有卖家可以标记交付')
        if order.status != 'awaiting_trade':
            raise ValidationError('该订单当前状态不能交付')
        order.status = 'trading'
        order.delivered_at = timezone.now()
        order.save(update_fields=['status', 'delivered_at', 'updated_at'])
        _log(order, 'awaiting_trade', 'trading', seller, 'seller', '卖家已交付商品')
        log_operation(seller, '标记已交付', 'order', order.pk, {'status': 'awaiting_trade'},
                      {'status': 'trading'}, request)
        notify(order.buyer, '卖家已交付商品',
               '请确认收货完成交易：《%s》' % order.product.title,
               '/orders/%s/' % order.order_no, verb='order', actor=seller)
    return order


def complete_order(order, buyer, request=None):
    """买家确认收货：交易中 → 已完成，商品售出，其他订单自动关闭。"""
    with transaction.atomic():
        order = Order.objects.select_for_update().select_related('product', 'seller').get(pk=order.pk)
        if order.buyer_id != buyer.pk:
            raise ValidationError('只有买家可以确认收货')
        if order.status == 'completed':
            return order
        if order.status != 'trading':
            raise ValidationError('该订单当前状态不能确认收货')
        order.status = 'completed'
        order.completed_at = timezone.now()
        order.save(update_fields=['status', 'completed_at', 'updated_at'])
        _log(order, 'trading', 'completed', buyer, 'buyer', '买家确认收货')
        product = Product.objects.select_for_update().get(pk=order.product_id)
        product.status = 'sold'
        product.sold_at = timezone.now()
        product.save(update_fields=['status', 'sold_at', 'updated_at'])
        order.payments.filter(status='unpaid').update(status='paid', paid_at=timezone.now())
        others = Order.objects.filter(product=product,
                                      status__in=['pending', 'awaiting_trade', 'trading']) \
            .exclude(pk=order.pk).select_related('buyer')
        for other in others:
            before_status = other.status
            other.status = 'closed'
            other.closed_at = timezone.now()
            other.cancel_reason = '商品已被其他买家购买'
            other.save(update_fields=['status', 'closed_at', 'cancel_reason', 'updated_at'])
            _log(other, before_status, 'closed', None, 'system', '商品已被其他买家购买')
            notify(other.buyer, '订单已自动关闭',
                   '《%s》已被其他同学购买' % product.title,
                   '/my/orders/', verb='order')
        log_operation(buyer, '确认收货完成交易', 'order', order.pk, {'status': 'trading'},
                      {'status': 'completed', 'amount': str(order.amount)}, request)
        notify(order.seller, '交易已完成',
               '《%s》已完成交易，金额 %.2f 元' % (product.title, order.amount),
               '/orders/%s/' % order.order_no, verb='order', actor=buyer)
    return order


def cancel_order(order, user, reason='', request=None):
    """买家可在待确认/待交易取消；卖家仅可在待确认取消。"""
    with transaction.atomic():
        order = Order.objects.select_for_update().select_related('product').get(pk=order.pk)
        if order.status in ('cancelled', 'closed'):
            raise ValidationError('订单已关闭')
        if order.status not in ('pending', 'awaiting_trade'):
            raise ValidationError('当前状态不能取消订单')
        if user.pk == order.buyer_id and order.status in ('pending', 'awaiting_trade'):
            role = 'buyer'
        elif user.pk == order.seller_id and order.status == 'pending':
            role = 'seller'
        else:
            raise ValidationError('无权取消该订单')
        before = order.status
        order.status = 'cancelled'
        order.cancel_reason = (reason or '主动取消')[:200]
        order.closed_at = timezone.now()
        order.save(update_fields=['status', 'cancel_reason', 'closed_at', 'updated_at'])
        _log(order, before, 'cancelled', user, role, order.cancel_reason)
        _restore_product(order.product)
        log_operation(user, '取消订单', 'order', order.pk, {'status': before},
                      {'status': 'cancelled', 'reason': order.cancel_reason}, request)
        other = order.seller if user.pk == order.buyer_id else order.buyer
        notify(other, '订单已取消',
               '《%s》的订单已取消：%s' % (order.product.title, order.cancel_reason),
               '/orders/%s/' % order.order_no, verb='order', actor=user)
    return order


def timeout_orders():
    """卖家 24 小时未确认，系统自动关闭订单。"""
    hours = getattr(settings, 'ORDER_CONFIRM_HOURS', 24)
    deadline = timezone.now() - timedelta(hours=hours)
    rows = Order.objects.filter(status='pending', created_at__lt=deadline) \
        .select_related('product', 'buyer')
    count = 0
    for order in rows:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=order.pk)
            if order.status != 'pending':
                continue
            order.status = 'closed'
            order.cancel_reason = '卖家超时未确认，系统自动关闭'
            order.closed_at = timezone.now()
            order.save(update_fields=['status', 'cancel_reason', 'closed_at', 'updated_at'])
            _log(order, 'pending', 'closed', None, 'system', order.cancel_reason)
            _restore_product(order.product)
            notify(order.buyer, '订单已超时关闭', '《%s》卖家 24 小时未确认，订单已关闭'
                   % order.product.title, '/my/orders/', verb='order')
            notify(order.seller, '订单已超时关闭', '《%s》超过 24 小时未确认，订单已关闭'
                   % order.product.title, '/my/orders/', verb='order')
            count += 1
    return count
