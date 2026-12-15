"""数据看板服务：核心指标、趋势、分布、日报聚合与 CSV 明细。"""
import csv
import io
from datetime import timedelta

from django.db.models import Sum
from django.utils import timezone

from accounts.models import User
from dashboard.models import DailyStat
from lostfound.models import ClaimApplication, LostFoundItem
from market.models import Product
from orders.models import Order
from moderation.models import Report


def _date_range(days):
    end = timezone.now()
    return end - timedelta(days=days - 1), end


def metrics(days=7):
    """6 张指标卡，口径写进页面说明（REQ-040）。"""
    start, end = _date_range(days)
    items = LostFoundItem.objects.filter(created_at__range=(start, end))
    products = Product.objects.filter(created_at__range=(start, end))
    publish_count = items.count() + products.count()

    returned = LostFoundItem.objects.filter(status='returned').count()
    finished = LostFoundItem.objects.exclude(status__in=['pending', 'draft']).count()
    return_rate = round(returned * 100.0 / finished, 1) if finished else 0.0

    claims = ClaimApplication.objects.all()
    claim_total = claims.count()
    claim_done = claims.filter(status='completed').count()
    claim_rate = round(claim_done * 100.0 / claim_total, 1) if claim_total else 0.0

    orders = Order.objects.filter(status='completed', completed_at__range=(start, end))
    gmv = orders.aggregate(total=Sum('amount'))['total'] or 0
    order_count = orders.count()

    reports = Report.objects.all()
    report_total = reports.count()
    report_done = reports.filter(status__in=['resolved', 'dismissed']).count()
    report_rate = round(report_done * 100.0 / report_total, 1) if report_total else 0.0

    return {
        'publish_count': publish_count,
        'return_rate': return_rate,
        'claim_rate': claim_rate,
        'gmv': gmv,
        'order_count': order_count,
        'report_rate': report_rate,
        'item_publish': items.count(),
        'product_publish': products.count(),
        'new_users': User.objects.filter(created_at__range=(start, end)).count(),
        'report_total': report_total,
    }


def trends(days=7):
    start, end = _date_range(days)
    rows = []
    total_max = 0
    for offset in range(days - 1, -1, -1):
        day = (end - timedelta(days=offset)).date()
        item_count = LostFoundItem.objects.filter(created_at__date=day).count()
        product_count = Product.objects.filter(created_at__date=day).count()
        order_count = Order.objects.filter(status='completed', completed_at__date=day).count()
        publish = item_count + product_count
        total_max = max(total_max, publish, order_count)
        rows.append({
            'date': day, 'label': day.strftime('%m-%d'),
            'publish': publish, 'orders': order_count,
        })
    for row in rows:
        row['publish_pct'] = round(row['publish'] * 100.0 / total_max, 1) if total_max else 0
        row['order_pct'] = round(row['orders'] * 100.0 / total_max, 1) if total_max else 0
    return rows


def campus_distribution():
    data = {}
    for item in LostFoundItem.objects.exclude(status__in=['draft', 'pending']).values('campus'):
        data[item['campus'] or '未填写'] = data.get(item['campus'] or '未填写', 0) + 1
    for product in Product.objects.exclude(status__in=['draft', 'pending']).values('campus'):
        data[product['campus'] or '未填写'] = data.get(product['campus'] or '未填写', 0) + 1
    total = sum(data.values()) or 1
    rows = sorted(data.items(), key=lambda kv: kv[1], reverse=True)[:6]
    return [{'name': name, 'count': count, 'pct': round(count * 100.0 / total, 1)}
            for name, count in rows]


def category_distribution():
    data = {}
    for item in LostFoundItem.objects.select_related('category'):
        key = item.category.name
        data[key] = data.get(key, 0) + 1
    for product in Product.objects.select_related('category'):
        key = product.category.name
        data[key] = data.get(key, 0) + 1
    total = sum(data.values()) or 1
    rows = sorted(data.items(), key=lambda kv: kv[1], reverse=True)[:6]
    return [{'name': name, 'count': count, 'pct': round(count * 100.0 / total, 1)}
            for name, count in rows]


def aggregate_daily(day=None):
    """按日聚合到 DailyStat，可重复执行（幂等）。"""
    day = day or timezone.now().date()
    rows = {}
    for item in LostFoundItem.objects.filter(created_at__date=day).values('campus'):
        key = item['campus'] or ''
        rows.setdefault(key, {})['publish_count'] = rows.setdefault(key, {}).get('publish_count', 0) + 1
    for product in Product.objects.filter(created_at__date=day).values('campus'):
        key = product['campus'] or ''
        rows.setdefault(key, {})['publish_count'] = rows.setdefault(key, {}).get('publish_count', 0) + 1
    for claim in ClaimApplication.objects.filter(created_at__date=day).values('item__campus'):
        key = claim['item__campus'] or ''
        rows.setdefault(key, {})['claim_count'] = rows.setdefault(key, {}).get('claim_count', 0) + 1
    for item in LostFoundItem.objects.filter(status='returned', updated_at__date=day).values('campus'):
        key = item['campus'] or ''
        rows.setdefault(key, {})['return_count'] = rows.setdefault(key, {}).get('return_count', 0) + 1
    for order in Order.objects.filter(status='completed', completed_at__date=day) \
            .values('product__campus').annotate(total=Sum('amount')):
        key = order['product__campus'] or ''
        entry = rows.setdefault(key, {})
        entry['order_count'] = entry.get('order_count', 0) + 1
        entry['gmv'] = entry.get('gmv', 0) + (order['total'] or 0)
    for user in User.objects.filter(date_joined__date=day).values('campus'):
        key = user['campus'] or ''
        rows.setdefault(key, {})['new_users'] = rows.setdefault(key, {}).get('new_users', 0) + 1
    for report in Report.objects.filter(created_at__date=day).values('id'):
        rows.setdefault('', {})['report_count'] = rows.setdefault('', {}).get('report_count', 0) + 1

    count = 0
    for campus, values in rows.items():
        DailyStat.objects.update_or_create(
            date=day, campus=campus,
            defaults={
                'publish_count': values.get('publish_count', 0),
                'claim_count': values.get('claim_count', 0),
                'return_count': values.get('return_count', 0),
                'order_count': values.get('order_count', 0),
                'gmv': values.get('gmv', 0),
                'new_users': values.get('new_users', 0),
                'report_count': values.get('report_count', 0),
            },
        )
        count += 1
    return count


EXPORT_COLUMNS = {
    'items': ['编号', '类型', '标题', '分类', '校区', '状态', '发布者', '浏览量', '发布时间'],
    'products': ['编号', '标题', '价格', '成色', '分类', '校区', '状态', '卖家', '发布时间'],
    'orders': ['订单号', '商品', '买家', '卖家', '金额', '状态', '完成时间'],
    'reports': ['编号', '对象类型', '对象编号', '原因', '状态', '处置', '处理人', '提交时间'],
}


def export_rows(data_type, start=None, end=None):
    if data_type == 'items':
        queryset = LostFoundItem.objects.select_related('category', 'publisher')
        if start:
            queryset = queryset.filter(created_at__date__gte=start)
        if end:
            queryset = queryset.filter(created_at__date__lte=end)
        return [[row.pk, row.get_type_display(), row.title, row.category.name, row.campus,
                 row.get_status_display(), row.publisher.display_name, row.view_count,
                 row.created_at.strftime('%Y-%m-%d %H:%M')] for row in queryset[:5000]]
    if data_type == 'products':
        queryset = Product.objects.select_related('category', 'seller')
        if start:
            queryset = queryset.filter(created_at__date__gte=start)
        if end:
            queryset = queryset.filter(created_at__date__lte=end)
        return [[row.pk, row.title, row.price, row.get_condition_display(), row.category.name,
                 row.campus, row.get_status_display(), row.seller.display_name,
                 row.created_at.strftime('%Y-%m-%d %H:%M')] for row in queryset[:5000]]
    if data_type == 'orders':
        queryset = Order.objects.select_related('product', 'buyer', 'seller')
        if start:
            queryset = queryset.filter(created_at__date__gte=start)
        if end:
            queryset = queryset.filter(created_at__date__lte=end)
        return [[row.order_no, row.product.title, row.buyer.display_name, row.seller.display_name,
                 row.amount, row.get_status_display(),
                 row.completed_at.strftime('%Y-%m-%d %H:%M') if row.completed_at else '']
                for row in queryset[:5000]]
    if data_type == 'reports':
        queryset = Report.objects.select_related('handler')
        if start:
            queryset = queryset.filter(created_at__date__gte=start)
        if end:
            queryset = queryset.filter(created_at__date__lte=end)
        return [[row.pk, row.get_target_type_display(), row.target_id, row.get_reason_type_display(),
                 row.get_status_display(), row.get_result_action_display(),
                 row.handler.display_name if row.handler else '',
                 row.created_at.strftime('%Y-%m-%d %H:%M')] for row in queryset[:5000]]
    return []


def build_csv(data_type, start=None, end=None):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(EXPORT_COLUMNS.get(data_type, []))
    for row in export_rows(data_type, start, end):
        writer.writerow(row)
    return buffer.getvalue()
