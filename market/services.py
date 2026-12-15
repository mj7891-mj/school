"""二手商品状态机与评价服务。"""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.services import adjust_credit
from core.models import SystemConfig
from core.services import log_operation
from market.models import Product
from notifications.services import notify


def review_enabled():
    return SystemConfig.get_bool('REVIEW_BEFORE_PUBLISH', settings.REVIEW_BEFORE_PUBLISH)


def review_product(product, reviewer, approved, reason='', request=None):
    with transaction.atomic():
        product = Product.objects.select_for_update().get(pk=product.pk)
        before = {'status': product.status, 'review_status': product.review_status}
        if approved:
            product.status = 'active'
            product.review_status = 'approved'
            product.reject_reason = ''
        else:
            product.status = 'rejected'
            product.review_status = 'rejected'
            product.reject_reason = reason[:200]
        product.save(update_fields=['status', 'review_status', 'reject_reason', 'updated_at'])
        log_operation(reviewer, '商品审核通过' if approved else '商品审核驳回',
                      'product', product.pk, before,
                      {'status': product.status, 'reason': reason}, request)
        notify(product.seller, '商品%s' % ('审核通过' if approved else '审核驳回'),
               product.title if approved else ('%s：%s' % (product.title, reason)),
               '/market/%s/' % product.pk, verb='review', actor=reviewer)
    return product


def shelf_product(product, seller, action, reason='', request=None):
    with transaction.atomic():
        product = Product.objects.select_for_update().get(pk=product.pk)
        if product.seller_id != seller.pk:
            raise ValidationError('只能操作自己的商品')
        if action == 'off':
            if product.status not in ('active', 'reserved'):
                raise ValidationError('当前状态不能下架')
            product.prev_status = product.status
            product.status = 'offline'
            log_operation(seller, '卖家下架商品', 'product', product.pk,
                          {'status': product.prev_status}, {'status': 'offline'}, request)
            notify(seller, '商品已下架', '《%s》已下架，可在我的商品中重新上架' % product.title,
                   '/my/products/', verb='shelf', actor=seller)
        elif action == 'on':
            if product.status not in ('offline', 'expired', 'rejected'):
                raise ValidationError('当前状态不能上架')
            product.status = 'pending' if review_enabled() else 'active'
            product.review_status = 'pending' if review_enabled() else 'approved'
            product.expires_at = timezone.now() + timedelta(days=settings.PRODUCT_EXPIRE_DAYS)
            log_operation(seller, '重新上架商品', 'product', product.pk,
                          {}, {'status': product.status}, request)
        else:
            raise ValidationError('未知操作')
        product.save()
    return product


def create_review(order, rater, score, tags, content, is_anonymous, request=None):
    from market.models import ProductReview

    with transaction.atomic():
        if order.status != 'completed':
            raise ValidationError('订单未完成，不能评价')
        if rater.pk not in (order.buyer_id, order.seller_id):
            raise ValidationError('只有交易双方可以评价')
        if order.reviews.filter(rater=rater).exists():
            raise ValidationError('你已经评价过该订单')
        if order.completed_at and timezone.now() - order.completed_at > timedelta(days=settings.REVIEW_VALID_DAYS):
            raise ValidationError('订单完成已超过 7 天，不能再评价')
        ratee = order.seller if rater.pk == order.buyer_id else order.buyer
        review = ProductReview.objects.create(
            order=order, rater=rater, ratee=ratee, score=int(score),
            tags=','.join(tags or []), content=(content or '')[:200],
            is_anonymous=is_anonymous,
        )
        if score >= 4:
            adjust_credit(ratee, 1, '收到好评', rater, request)
        elif score <= 2:
            adjust_credit(ratee, -3, '收到差评', rater, request)
        log_operation(rater, '提交交易评价', 'order', order.pk,
                      {}, {'score': score, 'ratee': ratee.pk}, request)
        notify(ratee, '你收到一条新评价',
               '%s 给你的评价：%s 星' % ('匿名用户' if is_anonymous else rater.display_name, score),
               '/users/%s/' % ratee.pk, verb='review', actor=rater)
    return review


def expire_products():
    now = timezone.now()
    rows = Product.objects.filter(status='active', expires_at__lt=now).select_related('seller')
    count = 0
    for product in rows:
        product.status = 'expired'
        product.save(update_fields=['status', 'updated_at'])
        notify(product.seller, '商品已过期',
               '《%s》超过 30 天未成交，已自动下架，可一键续期' % product.title,
               '/my/products/', verb='expire')
        count += 1
    return count


def notify_expiring_products():
    target = timezone.now() + timedelta(days=3)
    rows = Product.objects.filter(status='active', expires_at__lte=target,
                                  expires_at__gt=timezone.now()).select_related('seller')
    for product in rows:
        notify(product.seller, '商品即将过期',
               '《%s》将在 3 天内过期，请及时续期' % product.title,
               '/my/products/', verb='expire')
    return rows.count()
