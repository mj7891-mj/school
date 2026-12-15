"""失物招领视图：发布、审核、检索、认领、审批、交接。"""
import time
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import verified_required
from core.models import Favorite
from core.services import check_sensitive, paginate, process_image
from lostfound.forms import ClaimForm, ClaimReviewForm, HandoverForm, ItemForm
from lostfound.models import ClaimApplication, LostFoundItem
from lostfound.permissions import (can_claim, can_edit_item, can_handover,
                                   can_review_claim, can_view_contact, can_view_item)
from lostfound.services import (apply_claim, close_item, confirm_handover,
                                review_claim, review_enabled, withdraw_claim)

PUBLIC_STATUSES = ['active', 'claiming', 'handover', 'returned', 'closed', 'expired']
STATUS_BUCKETS = {
    'active': ['active'],
    'claiming': ['claiming', 'handover'],
    'pending': ['pending'],
    'returned': ['returned'],
    'closed': ['closed', 'expired', 'offline', 'banned'],
}


def _base_queryset():
    return LostFoundItem.objects.select_related('publisher', 'category').prefetch_related('images')


def _apply_filters(queryset, params):
    q = (params.get('q') or '').strip()
    if q:
        queryset = queryset.filter(
            Q(title__icontains=q) | Q(description__icontains=q) |
            Q(location__icontains=q) | Q(storage_place__icontains=q)
        )
    if params.get('type') in ('lost', 'found'):
        queryset = queryset.filter(type=params['type'])
    if params.get('category'):
        queryset = queryset.filter(category_id=params['category'])
    if params.get('campus'):
        queryset = queryset.filter(campus=params['campus'])
    if params.get('status') in STATUS_BUCKETS:
        queryset = queryset.filter(status__in=STATUS_BUCKETS[params['status']])
    days = params.get('days')
    if days and days.isdigit():
        queryset = queryset.filter(created_at__gte=timezone.now() - timedelta(days=int(days)))
    start = params.get('start')
    end = params.get('end')
    if start:
        queryset = queryset.filter(created_at__date__gte=start)
    if end:
        queryset = queryset.filter(created_at__date__lte=end)
    sort = params.get('sort') or 'latest'
    order_map = {
        'latest': '-created_at',
        'oldest': 'created_at',
        'hot': '-view_count',
        'expire': 'expires_at',
    }
    return queryset.order_by(order_map.get(sort, '-created_at')), sort


def item_list(request):
    queryset = _base_queryset()
    if not (request.user.is_authenticated and request.user.is_auditor):
        queryset = queryset.filter(status__in=PUBLIC_STATUSES)
    queryset, sort = _apply_filters(queryset, request.GET)
    page = paginate(request, queryset, 12)
    from core.models import Campus, Category
    return render(request, 'lostfound/list.html', {
        'nav': 'items', 'page_obj': page, 'rows': page.object_list,
        'total': page.paginator.count,
        'q': request.GET.get('q', ''), 'sort': sort,
        'campuses': Campus.objects.filter(is_active=True),
        'categories': Category.objects.filter(scope='lostfound', is_active=True),
        'cur': {
            'type': request.GET.get('type', ''),
            'category': request.GET.get('category', ''),
            'campus': request.GET.get('campus', ''),
            'status': request.GET.get('status', ''),
            'days': request.GET.get('days', ''),
        },
        'is_auditor': request.user.is_authenticated and request.user.is_auditor,
    })


def item_detail(request, pk):
    item = get_object_or_404(_base_queryset(), pk=pk)
    if not can_view_item(request.user, item):
        raise PermissionDenied('该信息当前不可查看')

    viewed = request.session.get('viewed_items', {})
    key = str(item.pk)
    last = viewed.get(key, 0)
    if time.time() - float(last or 0) > 1800:
        LostFoundItem.objects.filter(pk=item.pk).update(view_count=F('view_count') + 1)
        viewed[key] = time.time()
        request.session['viewed_items'] = viewed
        item.refresh_from_db(fields=['view_count'])

    claims = item.claims.select_related('applicant').order_by('created_at') \
        if request.user.is_authenticated and (
            request.user.pk == item.publisher_id or request.user.is_auditor) else []
    my_claim = None
    if request.user.is_authenticated:
        my_claim = item.claims.filter(applicant=request.user).order_by('-created_at').first()
    similar = LostFoundItem.objects.filter(
        status='active', category=item.category, campus=item.campus
    ).exclude(pk=item.pk).select_related('publisher')[:3]
    from core.models import Announcement
    return render(request, 'lostfound/detail.html', {
        'nav': 'items', 'item': item, 'claims': claims, 'my_claim': my_claim,
        'similar': similar,
        'can_manage': request.user.is_authenticated and request.user.pk == item.publisher_id,
        'can_edit': can_edit_item(request.user, item),
        'can_claim': can_claim(request.user, item),
        'contact_visible': can_view_contact(request.user, item),
        'claim_form': ClaimForm(),
        'is_favorited': request.user.is_authenticated and Favorite.objects.filter(
            user=request.user, target_type='item', target_id=item.pk).exists(),
        'announcement': Announcement.objects.filter(is_active=True).first(),
    })


@login_required
@verified_required
def item_create(request):
    form = ItemForm(request.POST or None, request.FILES or None,
                    initial={'type': request.GET.get('type', 'lost')})
    if request.method == 'POST' and form.is_valid():
        files = request.FILES.getlist('images')
        if not 1 <= len(files) <= settings.MAX_IMAGES_ITEM:
            form.add_error('images', '请上传 1-%s 张图片' % settings.MAX_IMAGES_ITEM)
        level, word = check_sensitive(form.cleaned_data['title'], form.cleaned_data['description'])
        if level == 'block':
            form.add_error(None, '内容命中拦截词「%s」，请修改后再提交' % word)
        if not form.errors:
            data = form.cleaned_data
            force_review = level == 'warn' or review_enabled()
            item = LostFoundItem.objects.create(
                type=data['type'], title=data['title'], description=data['description'],
                category=data['category'], campus=data['campus'], location=data['location'],
                happened_at=data['happened_at'], storage_place=data.get('storage_place', ''),
                contact=data.get('contact', ''), contact_visibility=data['contact_visibility'],
                reward=data.get('reward', ''), publisher=request.user,
                status='pending' if force_review else 'active',
                review_status='pending' if force_review else 'approved',
                expires_at=timezone.now() + timedelta(days=60),
            )
            try:
                for index, upload in enumerate(files):
                    item.images.create(image=process_image(upload), sort=index)
            except ValidationError as exc:
                item.delete()
                form.add_error('images', exc.messages[0])
            else:
                from core.services import log_operation
                log_operation(request.user, '发布失物信息', 'lostfound_item', item.pk,
                              {}, {'status': item.status}, request)
                if item.status == 'pending':
                    messages.success(request, '已提交，等待审核通过后展示')
                else:
                    messages.success(request, '发布成功')
                return redirect('item_detail', pk=item.pk)
    return render(request, 'lostfound/form.html', {'nav': 'publish', 'form': form, 'is_edit': False})


@login_required
def item_edit(request, pk):
    item = get_object_or_404(LostFoundItem, pk=pk)
    if not can_edit_item(request.user, item):
        raise PermissionDenied('只能编辑自己发布的信息')
    initial = {
        'type': item.type, 'title': item.title, 'category': item.category_id,
        'campus': item.campus, 'location': item.location,
        'happened_at': item.happened_at.strftime('%Y-%m-%dT%H:%M') if item.happened_at else '',
        'storage_place': item.storage_place, 'description': item.description,
        'contact': item.contact, 'contact_visibility': item.contact_visibility,
        'reward': item.reward,
    }
    form = ItemForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        locked = item.status in ('claiming', 'handover')
        if locked and (data['type'] != item.type or data['campus'] != item.campus):
            form.add_error(None, '已进入认领流程的物品不能修改类型与校区')
        files = request.FILES.getlist('images')
        if item.images.count() + len(files) > settings.MAX_IMAGES_ITEM:
            form.add_error('images', '图片总数不能超过 %s 张' % settings.MAX_IMAGES_ITEM)
        level, word = check_sensitive(data['title'], data['description'])
        if level == 'block':
            form.add_error(None, '内容命中拦截词「%s」，请修改后再提交' % word)
        if not form.errors:
            for field in ('type', 'title', 'description', 'category', 'campus', 'location',
                          'happened_at', 'storage_place', 'contact', 'contact_visibility', 'reward'):
                setattr(item, field, data[field])
            review_needed = review_enabled() or level == 'warn'
            if not locked and review_needed:
                item.status = 'pending'
                item.review_status = 'pending'
            item.updated_at = timezone.now()
            item.save()
            try:
                start = item.images.count()
                for index, upload in enumerate(files):
                    item.images.create(image=process_image(upload), sort=start + index)
            except ValidationError as exc:
                form.add_error('images', exc.messages[0])
            else:
                messages.success(request, '信息已更新' + ('，等待重新审核' if item.status == 'pending' else ''))
                return redirect('item_detail', pk=item.pk)
    return render(request, 'lostfound/form.html', {
        'nav': 'publish', 'form': form, 'is_edit': True, 'item': item,
    })


@login_required
@require_POST
def item_close(request, pk):
    item = get_object_or_404(LostFoundItem, pk=pk)
    if not can_edit_item(request.user, item):
        raise PermissionDenied('无权关闭该信息')
    try:
        close_item(item, request.user, request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '信息已关闭')
    return redirect('item_detail', pk=item.pk)


@login_required
@verified_required
def claim_create(request, pk):
    item = get_object_or_404(_base_queryset(), pk=pk)
    if item.publisher_id == request.user.pk:
        messages.error(request, '不能认领自己发布的信息')
        return redirect('item_detail', pk=item.pk)
    if not can_claim(request.user, item):
        messages.error(request, '该信息当前不可申请认领')
        return redirect('item_detail', pk=item.pk)
    form = ClaimForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        files = request.FILES.getlist('evidences')
        if not 1 <= len(files) <= 3:
            form.add_error('evidences', '请上传 1-3 张凭证图片')
        else:
            images = []
            try:
                for upload in files:
                    images.append(process_image(upload))
            except ValidationError as exc:
                form.add_error('evidences', exc.messages[0])
            else:
                try:
                    claim = apply_claim(item, request.user, form.cleaned_data['proof_text'],
                                        images, request)
                except ValidationError as exc:
                    form.add_error(None, exc.messages[0])
                else:
                    messages.success(request, '认领申请已提交，等待发布者审批')
                    return redirect('claim_detail', pk=claim.pk)
    return render(request, 'lostfound/claim_form.html', {'nav': 'myclaims', 'item': item, 'form': form})


@login_required
def my_items(request):
    queryset = LostFoundItem.objects.filter(publisher=request.user) \
        .select_related('category').prefetch_related('images').order_by('-created_at')
    status = request.GET.get('status')
    if status in STATUS_BUCKETS:
        queryset = queryset.filter(status__in=STATUS_BUCKETS[status])
    page = paginate(request, queryset, 10)
    return render(request, 'lostfound/my_items.html', {
        'nav': 'myposts', 'page_obj': page, 'rows': page.object_list,
        'cur_status': status or 'all',
    })


@login_required
def my_claims(request):
    submitted = ClaimApplication.objects.filter(applicant=request.user) \
        .select_related('item', 'item__publisher').order_by('-created_at')
    inbox = ClaimApplication.objects.filter(item__publisher=request.user) \
        .select_related('item', 'applicant').order_by('-created_at')
    status = request.GET.get('status')
    if status:
        submitted = submitted.filter(status=status)
        inbox = inbox.filter(status=status)
    return render(request, 'lostfound/my_claims.html', {
        'nav': 'myclaims', 'submitted': submitted, 'inbox': inbox,
        'pending_inbox': ClaimApplication.objects.filter(
            item__publisher=request.user, status='pending').count(),
        'cur_status': status or 'all',
    })


@login_required
def claim_detail(request, pk):
    claim = get_object_or_404(
        ClaimApplication.objects.select_related('item', 'applicant', 'reviewed_by')
        .prefetch_related('evidences'), pk=pk
    )
    allowed = request.user.pk in (claim.applicant_id, claim.item.publisher_id) or request.user.is_auditor
    if not allowed:
        raise PermissionDenied('无权查看该认领申请')
    return render(request, 'lostfound/claim_detail.html', {
        'nav': 'myclaims', 'claim': claim,
        'can_review': can_review_claim(request.user, claim) and claim.status == 'pending',
        'can_handover': can_handover(request.user, claim) and claim.status == 'approved',
        'is_publisher': request.user.pk == claim.item.publisher_id,
        'claim_form': ClaimReviewForm(),
    })


@login_required
@require_POST
def claim_review(request, pk):
    claim = get_object_or_404(ClaimApplication.objects.select_related('item'), pk=pk)
    if not can_review_claim(request.user, claim):
        raise PermissionDenied('只有发布者或审核员可以审批')
    approved = request.POST.get('action') == 'approve'
    reason = (request.POST.get('reason') or '').strip()
    try:
        review_claim(claim, request.user, approved, reason, request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '已同意认领申请' if approved else '已驳回认领申请')
    return redirect('claim_detail', pk=claim.pk)


@login_required
@require_POST
def claim_withdraw(request, pk):
    claim = get_object_or_404(ClaimApplication, pk=pk)
    try:
        withdraw_claim(claim, request.user, request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '申请已撤回')
    return redirect('my_claims')


@login_required
def claim_handover(request, pk):
    claim = get_object_or_404(
        ClaimApplication.objects.select_related('item', 'applicant'), pk=pk)
    if not can_handover(request.user, claim):
        raise PermissionDenied('无权操作该交接')
    form = HandoverForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            confirm_handover(claim, request.user, form.cleaned_data['location'], request)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            if claim.status == 'completed':
                messages.success(request, '双方已确认，物品状态更新为已归还')
            else:
                messages.success(request, '已确认交接，等待对方确认')
            return redirect('claim_detail', pk=claim.pk)
    return render(request, 'lostfound/handover.html', {
        'nav': 'myclaims', 'claim': claim, 'form': form,
    })
