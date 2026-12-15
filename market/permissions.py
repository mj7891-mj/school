"""二手市场对象级权限。"""
from accounts.permissions import is_admin, is_auditor


def can_edit_product(user, product):
    return bool(user.is_authenticated and (user.pk == product.seller_id or is_admin(user)))


def can_view_product(user, product):
    if product.status in ('active', 'reserved', 'trading', 'sold', 'expired', 'offline'):
        return True
    if not user.is_authenticated:
        return False
    return user.pk == product.seller_id or is_auditor(user)


def can_buy(user, product):
    if not user.is_authenticated:
        return False
    if not user.is_student_verified or user.status != 'normal' or user.credit_score < 60:
        return False
    if product.seller_id == user.pk or product.status != 'active':
        return False
    return not product.orders.filter(
        buyer=user, status__in=['pending', 'awaiting_trade', 'trading']
    ).exists()


def can_review_order(user, order):
    from datetime import timedelta
    from django.utils import timezone

    if not user.is_authenticated or order.status != 'completed':
        return False
    if user.pk not in (order.buyer_id, order.seller_id):
        return False
    if order.reviews.filter(rater=user).exists():
        return False
    if order.completed_at and timezone.now() - order.completed_at > timedelta(days=7):
        return False
    return True
