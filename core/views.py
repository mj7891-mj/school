"""公共视图：首页、全局搜索、规则、收藏、健康检查与错误页。"""
import json
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import connection
from django.db.models import F, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from core.models import Announcement, Campus, Category, Favorite, SystemConfig
from core.services import paginate
from lostfound.models import LostFoundItem
from market.models import Product

ITEM_PUBLIC = ['active', 'claiming', 'handover', 'returned']
PRODUCT_PUBLIC = ['active', 'reserved', 'trading', 'sold']


def home(request):
    items = LostFoundItem.objects.filter(status='active').select_related(
        'publisher', 'category').prefetch_related('images')[:6]
    products = Product.objects.filter(status='active').select_related(
        'seller', 'category').prefetch_related('images')[:6]
    stats = {
        'items': LostFoundItem.objects.exclude(status__in=['pending', 'draft']).count(),
        'returned': LostFoundItem.objects.filter(status='returned').count(),
        'products': Product.objects.exclude(status__in=['pending', 'draft']).count(),
        'orders': Product.objects.filter(status='sold').count(),
        'users': User.objects.count(),
    }
    return render(request, 'core/home.html', {
        'nav': 'home', 'items': items, 'products': products, 'stats': stats,
        'announcement': Announcement.objects.filter(is_active=True).order_by('-created_at').first(),
    })


def global_search(request):
    q = (request.GET.get('q') or '').strip()
    scope = request.GET.get('scope') or 'all'
    results = []
    if q:
        if scope in ('all', 'item'):
            items = LostFoundItem.objects.filter(
                Q(title__icontains=q) | Q(description__icontains=q) | Q(location__icontains=q),
                status__in=ITEM_PUBLIC,
            ).select_related('publisher', 'category')[:50]
            results.extend([{'kind': 'item', 'obj': row, 'url': '/lost-found/%s/' % row.pk}
                            for row in items])
        if scope in ('all', 'product'):
            products = Product.objects.filter(
                Q(title__icontains=q) | Q(description__icontains=q),
                status__in=PRODUCT_PUBLIC,
            ).select_related('seller', 'category')[:50]
            results.extend([{'kind': 'product', 'obj': row, 'url': '/market/%s/' % row.pk}
                            for row in products])
    page = paginate(request, results, 20) if results else None
    recommendations = []
    if q and not results:
        recommendations = list(LostFoundItem.objects.filter(status='active')[:3]) + \
            list(Product.objects.filter(status='active')[:3])
    return render(request, 'core/search.html', {
        'nav': 'search', 'q': q, 'scope': scope, 'page_obj': page,
        'results': page.object_list if page else [],
        'total': len(results), 'recommendations': recommendations[:3],
    })


def rules(request):
    return render(request, 'core/rules.html', {
        'nav': 'rules',
        'announcement': Announcement.objects.filter(is_active=True).order_by('-created_at').first(),
        'configs': SystemConfig.objects.all(),
    })


@login_required
def my_favorites(request):
    favorites = Favorite.objects.filter(user=request.user).order_by('-created_at')
    item_ids = [f.target_id for f in favorites if f.target_type == 'item']
    product_ids = [f.target_id for f in favorites if f.target_type == 'product']
    items = LostFoundItem.objects.filter(pk__in=item_ids).select_related('publisher', 'category') \
        .prefetch_related('images')
    products = Product.objects.filter(pk__in=product_ids).select_related('seller', 'category') \
        .prefetch_related('images')
    return render(request, 'core/favorites.html', {
        'nav': 'favorites', 'items': items, 'products': products,
        'item_count': len(item_ids), 'product_count': len(product_ids),
    })


@login_required
@require_POST
def toggle_favorite(request):
    target_type = request.POST.get('target_type')
    target_id = request.POST.get('target_id')
    if target_type not in ('item', 'product') or not str(target_id).isdigit():
        messages.error(request, '收藏参数不合法')
        return redirect(request.POST.get('next') or '/')

    model = LostFoundItem if target_type == 'item' else Product
    target = get_object_or_404(model, pk=target_id)
    favorite, created = Favorite.objects.get_or_create(
        user=request.user, target_type=target_type, target_id=target.pk)
    if created:
        model.objects.filter(pk=target.pk).update(favorite_count=F('favorite_count') + 1)
        messages.success(request, '已收藏')
    else:
        favorite.delete()
        model.objects.filter(pk=target.pk).update(favorite_count=max(0, target.favorite_count - 1))
        messages.info(request, '已取消收藏')
    return redirect(request.POST.get('next') or target_detail_url(target_type, target.pk))


def target_detail_url(target_type, pk):
    return '/lost-found/%s/' % pk if target_type == 'item' else '/market/%s/' % pk


def healthz(request):
    db_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except Exception:  # noqa: BLE001 - 健康检查必须返回结构化结果
        db_ok = False
    cache.set('healthz', 'ok', 10)
    cache_ok = cache.get('healthz') == 'ok'
    payload = {
        'status': 'ok' if db_ok and cache_ok else 'degraded',
        'db': 'ok' if db_ok else 'error',
        'cache': 'ok' if cache_ok else 'error',
        'time': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    return JsonResponse(payload, status=200 if db_ok else 503)


def error_403(request, exception=None):
    return render(request, 'errors/403.html', status=403)


def error_404(request, exception=None):
    return render(request, 'errors/404.html', status=404)


def error_500(request):
    return render(request, 'errors/500.html', status=500)
