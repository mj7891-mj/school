"""二手市场视图：列表检索、详情、发布编辑、上下架与我的商品。"""
import time
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import verified_required
from core.models import Campus, Category, Favorite
from core.services import check_sensitive, log_operation, paginate, process_image
from market.forms import ProductForm
from market.models import Product, ProductReview
from market.permissions import can_buy, can_edit_product, can_view_product
from market.services import review_enabled, shelf_product

PUBLIC_STATUSES = ['active', 'reserved', 'trading', 'sold', 'expired']
STATUS_BUCKETS = {
    'on_sale': ['active'],
    'reserved': ['reserved', 'trading'],
    'sold': ['sold'],
    'offline': ['offline', 'expired', 'banned', 'rejected'],
}


def _base_queryset():
    return Product.objects.select_related('seller', 'category').prefetch_related('images')


def _to_decimal(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _apply_filters(queryset, params):
    q = (params.get('q') or '').strip()
    if q:
        queryset = queryset.filter(Q(title__icontains=q) | Q(description__icontains=q) |
                                   Q(trade_location__icontains=q))
    if params.get('category'):
        queryset = queryset.filter(category_id=params['category'])
    if params.get('campus'):
        queryset = queryset.filter(campus=params['campus'])
    if params.get('condition'):
        queryset = queryset.filter(condition=params['condition'])
    if params.get('status') in STATUS_BUCKETS:
        queryset = queryset.filter(status__in=STATUS_BUCKETS[params['status']])

    # 价格区间：min > max 时自动交换，保证条件仍可生效（TC-018）
    price_min = _to_decimal(params.get('price_min'))
    price_max = _to_decimal(params.get('price_max'))
    swapped = False
    if price_min is not None and price_max is not None and price_min > price_max:
        price_min, price_max = price_max, price_min
        swapped = True
    if price_min is not None:
        queryset = queryset.filter(price__gte=price_min)
    if price_max is not None:
        queryset = queryset.filter(price__lte=price_max)

    sort = params.get('sort') or 'latest'
    order_map = {
        'latest': '-created_at',
        'price_asc': 'price',
        'price_desc': '-price',
        'expire': 'expires_at',
        'hot': '-view_count',
    }
    return queryset.order_by(order_map.get(sort, '-created_at')), sort, swapped


def product_list(request):
    queryset = _base_queryset()
    if not (request.user.is_authenticated and request.user.is_auditor):
        queryset = queryset.filter(status__in=PUBLIC_STATUSES)
    queryset, sort, swapped = _apply_filters(queryset, request.GET)
    page = paginate(request, queryset, 12)
    recommendations = Product.objects.filter(status='active').select_related('seller')[:3] \
        if not page.object_list else []
    return render(request, 'market/list.html', {
        'nav': 'market', 'page_obj': page, 'rows': page.object_list,
        'total': page.paginator.count, 'q': request.GET.get('q', ''), 'sort': sort,
        'campuses': Campus.objects.filter(is_active=True),
        'categories': Category.objects.filter(scope='market', is_active=True),
        'conditions': Product.CONDITION_CHOICES,
        'cur': {
            'category': request.GET.get('category', ''),
            'campus': request.GET.get('campus', ''),
            'condition': request.GET.get('condition', ''),
            'status': request.GET.get('status', ''),
            'price_min': request.GET.get('price_min', ''),
            'price_max': request.GET.get('price_max', ''),
        },
        'price_swapped': swapped,
        'recommendations': recommendations,
    })


def product_detail(request, pk):
    product = get_object_or_404(_base_queryset(), pk=pk)
    if not can_view_product(request.user, product):
        raise PermissionDenied('该商品当前不可查看')

    viewed = request.session.get('viewed_products', {})
    key = str(product.pk)
    if time.time() - float(viewed.get(key, 0) or 0) > 1800:
        Product.objects.filter(pk=product.pk).update(view_count=F('view_count') + 1)
        viewed[key] = time.time()
        request.session['viewed_products'] = viewed
        product.refresh_from_db(fields=['view_count'])

    seller = product.seller
    similar = Product.objects.filter(status='active', category=product.category) \
        .exclude(pk=product.pk).select_related('seller')[:3]
    reviews = ProductReview.objects.filter(ratee=seller).select_related('rater').order_by('-created_at')[:5]
    return render(request, 'market/detail.html', {
        'nav': 'market', 'product': product, 'seller': seller,
        'seller_sold': seller.products.filter(status='sold').count(),
        'similar': similar, 'reviews': reviews,
        'review_avg': round(
            sum(r.score for r in reviews) / len(reviews), 1) if reviews else None,
        'can_edit': can_edit_product(request.user, product),
        'can_buy': can_buy(request.user, product),
        'is_favorited': request.user.is_authenticated and Favorite.objects.filter(
            user=request.user, target_type='product', target_id=product.pk).exists(),
    })


@login_required
@verified_required
def product_create(request):
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        files = request.FILES.getlist('images')
        if not 1 <= len(files) <= settings.MAX_IMAGES_PRODUCT:
            form.add_error('images', '请上传 1-%s 张图片' % settings.MAX_IMAGES_PRODUCT)
        level, word = check_sensitive(data['title'], data['description'])
        if level == 'block':
            form.add_error(None, '内容命中拦截词「%s」，请修改后再提交' % word)
        if not form.errors:
            need_review = review_enabled() or level == 'warn'
            product = Product.objects.create(
                title=data['title'], description=data['description'],
                price=data['price'], original_price=data.get('original_price') or None,
                condition=data['condition'], category=data['category'],
                campus=data['campus'], trade_location=data['trade_location'],
                seller=request.user,
                status='pending' if need_review else 'active',
                review_status='pending' if need_review else 'approved',
                expires_at=timezone.now() + timedelta(days=settings.PRODUCT_EXPIRE_DAYS),
            )
            try:
                for index, upload in enumerate(files):
                    product.images.create(image=process_image(upload), sort=index)
            except ValidationError as exc:
                product.delete()
                form.add_error('images', exc.messages[0])
            else:
                log_operation(request.user, '发布二手商品', 'product', product.pk,
                              {}, {'status': product.status}, request)
                messages.success(request, '已提交，等待审核通过后展示' if need_review else '发布成功')
                return redirect('product_detail', pk=product.pk)
    return render(request, 'market/form.html', {'nav': 'publish_market', 'form': form, 'is_edit': False})


@login_required
def product_edit(request, pk):
    product = get_object_or_404(Product.objects.prefetch_related('images'), pk=pk)
    if not can_edit_product(request.user, product):
        raise PermissionDenied('只能编辑自己发布的商品')
    initial = {
        'title': product.title, 'description': product.description,
        'price': product.price, 'original_price': product.original_price,
        'condition': product.condition, 'category': product.category_id,
        'campus': product.campus, 'trade_location': product.trade_location,
    }
    form = ProductForm(request.POST or None, request.FILES or None, initial=initial)
    locked = product.orders.filter(status__in=['pending', 'awaiting_trade', 'trading']).exists()
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        if locked and data['price'] != product.price:
            form.add_error('price', '该商品已有进行中的订单，暂不能修改价格')
        files = request.FILES.getlist('images')
        if product.images.count() + len(files) > settings.MAX_IMAGES_PRODUCT:
            form.add_error('images', '图片总数不能超过 %s 张' % settings.MAX_IMAGES_PRODUCT)
        level, word = check_sensitive(data['title'], data['description'])
        if level == 'block':
            form.add_error(None, '内容命中拦截词「%s」，请修改后再提交' % word)
        if not form.errors:
            for field in ('title', 'description', 'price', 'original_price', 'condition',
                          'category', 'campus', 'trade_location'):
                setattr(product, field, data[field])
            if product.status in ('rejected', 'banned', 'offline', 'expired') and review_enabled():
                product.status = 'pending'
                product.review_status = 'pending'
            product.updated_at = timezone.now()
            product.save()
            try:
                start = product.images.count()
                for index, upload in enumerate(files):
                    product.images.create(image=process_image(upload), sort=start + index)
            except ValidationError as exc:
                form.add_error('images', exc.messages[0])
            else:
                log_operation(request.user, '编辑二手商品', 'product', product.pk,
                              {}, {'status': product.status}, request)
                messages.success(request, '商品已更新')
                return redirect('product_detail', pk=product.pk)
    return render(request, 'market/form.html', {
        'nav': 'my_products', 'form': form, 'is_edit': True, 'product': product,
        'images': product.images.all(), 'locked': locked,
    })


@login_required
@require_POST
def product_shelf(request, pk):
    product = get_object_or_404(Product, pk=pk)
    action = request.POST.get('action') or 'off'
    try:
        shelf_product(product, request.user, action, request.POST.get('reason', ''), request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '商品已下架' if action == 'off' else '商品已提交上架')
    return redirect(request.POST.get('next') or 'my_products')


@login_required
@require_POST
def product_renew(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if product.seller_id != request.user.pk:
        raise PermissionDenied('只能续期自己的商品')
    if product.status != 'expired':
        messages.error(request, '只有已过期的商品可以续期')
        return redirect('my_products')
    product.status = 'pending' if review_enabled() else 'active'
    product.review_status = 'pending' if review_enabled() else 'approved'
    product.expires_at = timezone.now() + timedelta(days=settings.PRODUCT_EXPIRE_DAYS)
    product.save(update_fields=['status', 'review_status', 'expires_at', 'updated_at'])
    log_operation(request.user, '商品续期', 'product', product.pk, {}, {'status': product.status}, request)
    messages.success(request, '已续期 30 天')
    return redirect('my_products')


@login_required
def my_products(request):
    queryset = Product.objects.filter(seller=request.user).select_related('category') \
        .prefetch_related('images').order_by('-created_at')
    status = request.GET.get('status') or 'all'
    if status in STATUS_BUCKETS:
        queryset = queryset.filter(status__in=STATUS_BUCKETS[status])
    page = paginate(request, queryset, 10)
    base = Product.objects.filter(seller=request.user)
    counts = {
        'all': base.count(),
        'active': base.filter(status__in=STATUS_BUCKETS['on_sale']).count(),
        'reserved': base.filter(status__in=STATUS_BUCKETS['reserved']).count(),
        'sold': base.filter(status='sold').count(),
        'offline': base.filter(status__in=STATUS_BUCKETS['offline']).count(),
    }
    return render(request, 'market/my_products.html', {
        'nav': 'my_products', 'page_obj': page, 'rows': page.object_list,
        'cur_status': status, 'counts': counts,
    })
