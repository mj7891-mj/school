"""定时任务入口：过期内容、认领/订单超时、封禁解除、日报聚合。

开发环境用 `python manage.py run_tasks`（或 cron / Celery beat 调用同名任务）；
生产可映射到 Celery beat 调度。
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User, UserBan
from dashboard.services import aggregate_daily
from lostfound.services import expire_items, timeout_claims
from market.services import expire_products, notify_expiring_products
from orders.services import timeout_orders


class Command(BaseCommand):
    help = '执行过期扫描、超时关闭、封禁解除与日报聚合'

    def add_arguments(self, parser):
        parser.add_argument('--no-daily', action='store_true', help='跳过日报聚合')

    def handle(self, *args, **options):
        now = timezone.now()

        expired_items = expire_items()
        expired_products = expire_products()
        expiring_notified = notify_expiring_products()
        timed_out_claims = timeout_claims()
        timed_out_orders = timeout_orders()

        unbanned = 0
        for user in User.objects.filter(status='banned', banned_until__lte=now):
            user.status = 'normal'
            user.banned_until = None
            user.ban_reason = ''
            user.save(update_fields=['status', 'banned_until', 'ban_reason'])
            UserBan.objects.filter(user=user, is_active=True).update(is_active=False)
            unbanned += 1

        daily = 0
        if not options['no_daily']:
            daily = aggregate_daily(timezone.now().date() - timedelta(days=1))

        self.stdout.write(self.style.SUCCESS(
            '任务完成：过期失物 %s 条，过期商品 %s 条，续期提醒 %s 条，'
            '认领超时 %s 条，订单超时 %s 条，解封 %s 人，日报聚合 %s 组'
            % (expired_items, expired_products, expiring_notified, timed_out_claims,
               timed_out_orders, unbanned, daily)))
