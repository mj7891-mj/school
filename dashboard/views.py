"""数据看板视图：指标卡、趋势、分布与 CSV 导出。"""
from datetime import datetime

from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from accounts.permissions import role_required
from dashboard.services import (build_csv, campus_distribution, category_distribution,
                                metrics, trends)


@role_required('auditor')
def dashboard_overview(request):
    try:
        days = int(request.GET.get('days') or 7)
    except (TypeError, ValueError):
        days = 7
    if days not in (7, 30):
        days = 7
    cache_key = 'dashboard:%s' % days
    data = cache.get(cache_key)
    if data is None:
        data = {
            'metrics': metrics(days),
            'trends': trends(days),
            'campuses': campus_distribution(),
            'categories': category_distribution(),
        }
        cache.set(cache_key, data, 300)
    return render(request, 'dashboard/overview.html', {
        'nav': 'dashboard', 'days': days,
        'metrics': data['metrics'], 'trends': data['trends'],
        'campuses': data['campuses'], 'categories': data['categories'],
        'trend_days': 7 if days == 7 else 30,
    })


@role_required('admin')
def dashboard_export(request):
    data_type = request.GET.get('type') or 'orders'
    if data_type not in ('items', 'products', 'orders', 'reports'):
        data_type = 'orders'
    start = _parse_date(request.GET.get('start'))
    end = _parse_date(request.GET.get('end'))
    content = build_csv(data_type, start, end)
    filename = 'campus-loop-%s-%s.csv' % (data_type, timezone.now().strftime('%Y%m%d'))
    response = HttpResponse(content, content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="%s"' % filename
    return response


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError:
        return None
