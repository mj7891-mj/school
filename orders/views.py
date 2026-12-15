"""订单视图：下单、我的订单、详情、状态流转与评价。"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import is_admin, verified_required
from core.services import paginate
from market.forms import ReviewForm
from market.models import Product
from market.permissions import can_buy, can_review_order
from market.services import create_review
from orders.forms import OrderCreateForm
from orders.models import Order
from orders.services import (cancel_order, complete_order, confirm_order,
                             create_order, deliver_order)

STATUS_BUCKETS = {
    'pending': ['pending'],
    'awaiting_trade': ['awaiting_trade'],
    'trading': ['trading'],
    'completed': ['completed'],
    'closed': ['cancelled', 'closed'],
}


@login_required
@verified_required
def order_create(request, product_id):
    product = get_object_or_404(Product.objects.select_related('seller'), pk=product_id)
    if not can_buy(request.user, product):
        messages.error(request, '该商品当前不可下单')
        return redirect('product_detail', pk=product.pk)
    form = OrderCreateForm(request.POST or None, initial={
        'trade_location': product.trade_location,
    })
    if request.method == 'POST' and form.is_valid():
        try:
            order = create_order(request.user, product, form.cleaned_data, request)
        except ValidationError as exc:
            form.add_error(None, exc.messages[0])
        else:
            messages.success(request, '下单成功，等待卖家确认')
            return redirect('order_detail', order_no=order.order_no)
    return render(request, 'orders/create.html', {
        'nav': 'market', 'product': product, 'form': form,
    })


@login_required
def order_list(request):
    role = request.GET.get('role') or 'buy'
    if role == 'sell':
        queryset = Order.objects.filter(seller=request.user)
    else:
        queryset = Order.objects.filter(buyer=request.user)
    queryset = queryset.select_related('product', 'buyer', 'seller').order_by('-created_at')
    status = request.GET.get('status')
    if status in STATUS_BUCKETS:
        queryset = queryset.filter(status__in=STATUS_BUCKETS[status])
    page = paginate(request, queryset, 10)
    base = Order.objects.filter(seller=request.user) if role == 'sell' \
        else Order.objects.filter(buyer=request.user)
    counts = {
        'all': base.count(),
        'pending': base.filter(status='pending').count(),
        'awaiting_trade': base.filter(status='awaiting_trade').count(),
        'trading': base.filter(status='trading').count(),
        'completed': base.filter(status='completed').count(),
        'closed': base.filter(status__in=['cancelled', 'closed']).count(),
    }
    return render(request, 'orders/list.html', {
        'nav': 'myorders', 'page_obj': page, 'rows': page.object_list,
        'role': role, 'cur_status': status or 'all', 'counts': counts,
    })


def _get_order_for(user, order_no):
    order = get_object_or_404(
        Order.objects.select_related('product', 'buyer', 'seller').prefetch_related('logs'),
        order_no=order_no,
    )
    if user.pk not in (order.buyer_id, order.seller_id) and not is_admin(user):
        raise PermissionDenied('无权查看该订单')
    return order


@login_required
def order_detail(request, order_no):
    order = _get_order_for(request.user, order_no)
    return render(request, 'orders/detail.html', {
        'nav': 'myorders', 'order': order,
        'is_buyer': request.user.pk == order.buyer_id,
        'is_seller': request.user.pk == order.seller_id,
        'can_review': can_review_order(request.user, order),
        'logs': order.logs.select_related('operator').order_by('created_at'),
        'payments': order.payments.all(),
        'reviewed': order.reviews.filter(rater=request.user).exists(),
    })


@login_required
@require_POST
def order_confirm(request, order_no):
    order = get_object_or_404(Order, order_no=order_no)
    try:
        confirm_order(order, request.user, request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '已确认订单，请按约定完成线下交易')
    return redirect('order_detail', order_no=order_no)


@login_required
@require_POST
def order_deliver(request, order_no):
    order = get_object_or_404(Order, order_no=order_no)
    try:
        deliver_order(order, request.user, request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '已标记交付，等待买家确认收货')
    return redirect('order_detail', order_no=order_no)


@login_required
@require_POST
def order_complete(request, order_no):
    order = get_object_or_404(Order, order_no=order_no)
    try:
        complete_order(order, request.user, request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '交易已完成，别忘记给对方评价')
    return redirect('order_detail', order_no=order_no)


@login_required
@require_POST
def order_cancel(request, order_no):
    order = get_object_or_404(Order, order_no=order_no)
    try:
        cancel_order(order, request.user, request.POST.get('reason', ''), request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '订单已取消')
    return redirect('order_detail', order_no=order_no)


@login_required
def review_create(request, order_no):
    order = _get_order_for(request.user, order_no)
    if not can_review_order(request.user, order):
        messages.error(request, '当前不可评价该订单')
        return redirect('order_detail', order_no=order_no)
    form = ReviewForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        try:
            create_review(order, request.user, data['score'], data['tags'],
                          data['content'], data['is_anonymous'], request)
        except ValidationError as exc:
            form.add_error(None, exc.messages[0])
        else:
            messages.success(request, '评价已提交，感谢你的反馈')
            return redirect('order_detail', order_no=order_no)
    return render(request, 'orders/review.html', {
        'nav': 'myorders', 'order': order, 'form': form,
    })
