"""治理后台视图：内容审核、举报处理、用户管理、敏感词、日志、申诉、认证。"""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import StudentVerification, User
from accounts.permissions import role_required
from accounts.services import review_verification, unban_user
from core.models import OperationLog
from core.services import paginate, process_image
from lostfound.models import LostFoundItem
from market.models import Product
from moderation.forms import AppealForm, HandleReportForm, ReportForm, SensitiveWordForm
from moderation.models import Appeal, Report, SensitiveWord
from moderation.services import (create_appeal, create_report, handle_report,
                                 moderation_stats, report_snapshot, review_appeal,
                                 review_content)


@role_required('auditor')
def moderation_index(request):
    stats = moderation_stats()
    recent_reports = Report.objects.select_related('reporter').order_by('-created_at')[:5]
    return render(request, 'moderation/index.html', {
        'nav': 'moderation', 'stats': stats, 'recent_reports': recent_reports,
    })


@role_required('auditor')
def content_queue(request):
    kind = request.GET.get('kind') or 'all'
    items = LostFoundItem.objects.filter(status='pending').select_related('publisher', 'category')
    products = Product.objects.filter(status='pending').select_related('seller', 'category')
    if kind == 'item':
        products = products.none()
    elif kind == 'product':
        items = items.none()
    return render(request, 'moderation/content.html', {
        'nav': 'moderation', 'items': items[:100], 'products': products[:100],
        'kind': kind,
        'item_total': items.count(), 'product_total': products.count(),
    })


@role_required('auditor')
@require_POST
def content_review(request, kind, pk):
    approved = request.POST.get('action') == 'approve'
    reason = (request.POST.get('reason') or '').strip()
    if not approved and not reason:
        messages.error(request, '驳回必须填写原因')
        return redirect('content_queue')
    try:
        review_content(kind, pk, request.user, approved, reason, request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '已通过审核' if approved else '已驳回并通知发布者')
    return redirect('content_queue')


@login_required
def report_create(request):
    initial = {
        'target_type': request.GET.get('target_type', 'item'),
        'target_id': request.GET.get('target_id', ''),
    }
    form = ReportForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        files = request.FILES.getlist('images')
        if len(files) > 3:
            form.add_error('images', '最多上传 3 张凭证图片')
        else:
            images = []
            try:
                for upload in files:
                    images.append(process_image(upload))
            except ValidationError as exc:
                form.add_error('images', exc.messages[0])
            else:
                try:
                    report = create_report(request.user, form.cleaned_data, images, request)
                except ValidationError as exc:
                    form.add_error(None, exc.messages[0])
                else:
                    messages.success(request, '举报已提交，审核员会尽快处理')
                    return redirect('/')
    return render(request, 'moderation/report_form.html', {'nav': '', 'form': form})


@role_required('auditor')
def report_list(request):
    queryset = Report.objects.select_related('reporter', 'handler').order_by('-created_at')
    status = request.GET.get('status') or 'pending'
    if status in ('pending', 'processing', 'resolved', 'dismissed'):
        queryset = queryset.filter(status=status)
    target_type = request.GET.get('target_type')
    if target_type in ('item', 'product', 'user', 'review'):
        queryset = queryset.filter(target_type=target_type)
    page = paginate(request, queryset, 15)
    base = Report.objects.all()
    counts = {
        'pending': base.filter(status='pending').count(),
        'processing': base.filter(status='processing').count(),
        'resolved': base.filter(status='resolved').count(),
        'dismissed': base.filter(status='dismissed').count(),
    }
    return render(request, 'moderation/reports.html', {
        'nav': 'moderation', 'page_obj': page, 'rows': page.object_list,
        'cur_status': status, 'cur_type': target_type or '', 'counts': counts,
        'target_types': Report.TARGET_CHOICES,
        'timeout_before': timezone.now() - timedelta(hours=24),
    })


@role_required('auditor')
def report_detail(request, pk):
    report = get_object_or_404(Report.objects.select_related('reporter', 'handler'), pk=pk)
    history = Report.objects.filter(target_type=report.target_type,
                                    target_id=report.target_id).exclude(pk=report.pk)[:5]
    return render(request, 'moderation/report_detail.html', {
        'nav': 'moderation', 'report': report, 'snapshot': report_snapshot(report),
        'history': history, 'form': HandleReportForm(), 'appeals': report.appeals.all(),
    })


@role_required('auditor')
@require_POST
def report_handle(request, pk):
    report = get_object_or_404(Report, pk=pk)
    form = HandleReportForm(request.POST)
    if not form.is_valid():
        messages.error(request, '处置参数不合法，请检查后重试')
        return redirect('report_detail', pk=pk)
    action = form.cleaned_data['action']
    if action == 'ban' and not request.user.is_platform_admin:
        messages.error(request, '只有平台管理员可以封禁用户')
        return redirect('report_detail', pk=pk)
    try:
        handle_report(report, request.user, action, form.cleaned_data.get('remark', ''),
                      request, form.cleaned_data.get('ban_days') or 30)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '举报已处理')
    return redirect('report_detail', pk=pk)


@role_required('auditor')
def user_list(request):
    queryset = User.objects.all().order_by('-created_at')
    q = (request.GET.get('q') or '').strip()
    if q:
        queryset = queryset.filter(Q(username__icontains=q) | Q(nickname__icontains=q) |
                                   Q(student_no__icontains=q) | Q(phone__icontains=q))
    status = request.GET.get('status')
    if status in ('normal', 'muted', 'banned'):
        queryset = queryset.filter(status=status)
    page = paginate(request, queryset, 20)
    return render(request, 'moderation/users.html', {
        'nav': 'moderation', 'page_obj': page, 'rows': page.object_list,
        'q': q, 'cur_status': status or 'all',
        'total': page.paginator.count,
    })


@role_required('auditor')
def user_detail_admin(request, pk):
    target = get_object_or_404(User, pk=pk)
    return render(request, 'moderation/user_detail.html', {
        'nav': 'moderation', 'target': target,
        'bans': target.bans.select_related('operator').order_by('-created_at'),
        'logs': OperationLog.objects.filter(target_type='user', target_id=str(target.pk))[:20],
        'items': target.lost_found_items.all()[:10],
        'products': target.products.all()[:10],
        'can_ban': request.user.is_platform_admin,
    })


@role_required('admin')
@require_POST
def user_ban(request, pk):
    from accounts.services import ban_user
    target = get_object_or_404(User, pk=pk)
    days = request.POST.get('days')
    reason = (request.POST.get('reason') or '').strip()
    if not reason:
        messages.error(request, '封禁必须填写原因')
        return redirect('user_detail_admin', pk=pk)
    try:
        ban_days = max(1, int(days)) if days else 30
    except (TypeError, ValueError):
        ban_days = 30
    ban_user(target, request.user, ban_days, reason, None, request)
    messages.success(request, '用户已封禁')
    return redirect('user_detail_admin', pk=pk)


@role_required('admin')
@require_POST
def user_unban(request, pk):
    target = get_object_or_404(User, pk=pk)
    unban_user(target, request.user, request)
    messages.success(request, '已解除封禁')
    return redirect('user_detail_admin', pk=pk)


@role_required('auditor')
def word_list(request):
    form = SensitiveWordForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, '敏感词已添加')
        return redirect('word_list')
    words = SensitiveWord.objects.all()
    level = request.GET.get('level')
    if level in ('block', 'warn'):
        words = words.filter(level=level)
    return render(request, 'moderation/words.html', {
        'nav': 'moderation', 'form': form, 'words': words, 'cur_level': level or 'all',
    })


@role_required('auditor')
@require_POST
def word_delete(request, pk):
    word = get_object_or_404(SensitiveWord, pk=pk)
    word.delete()
    messages.success(request, '敏感词已删除')
    return redirect('word_list')


@role_required('admin')
def log_list(request):
    queryset = OperationLog.objects.select_related('actor').order_by('-created_at')
    q = (request.GET.get('q') or '').strip()
    if q:
        queryset = queryset.filter(Q(action__icontains=q) | Q(target_type__icontains=q) |
                                   Q(target_id__icontains=q) | Q(actor__username__icontains=q))
    page = paginate(request, queryset, 20)
    return render(request, 'moderation/logs.html', {
        'nav': 'moderation', 'page_obj': page, 'rows': page.object_list, 'q': q,
    })


@role_required('admin')
def appeal_list(request):
    queryset = Appeal.objects.select_related('report', 'user').order_by('-created_at')
    status = request.GET.get('status') or 'pending'
    if status in ('pending', 'approved', 'rejected'):
        queryset = queryset.filter(status=status)
    page = paginate(request, queryset, 15)
    return render(request, 'moderation/appeals.html', {
        'nav': 'moderation', 'page_obj': page, 'rows': page.object_list,
        'cur_status': status,
    })


@role_required('admin')
@require_POST
def appeal_review(request, pk):
    appeal = get_object_or_404(Appeal, pk=pk)
    approved = request.POST.get('action') == 'approve'
    try:
        review_appeal(appeal, request.user, approved, request.POST.get('result', ''), request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, '申诉已处理')
    return redirect('appeal_list')


@role_required('auditor')
def verification_list(request):
    queryset = StudentVerification.objects.select_related('user').order_by('-created_at')
    status = request.GET.get('status') or 'pending'
    if status in ('pending', 'approved', 'rejected'):
        queryset = queryset.filter(status=status)
    page = paginate(request, queryset, 15)
    return render(request, 'moderation/verifications.html', {
        'nav': 'moderation', 'page_obj': page, 'rows': page.object_list,
        'cur_status': status,
        'counts': {
            'pending': StudentVerification.objects.filter(status='pending').count(),
            'approved': StudentVerification.objects.filter(status='approved').count(),
            'rejected': StudentVerification.objects.filter(status='rejected').count(),
        },
    })


@role_required('auditor')
@require_POST
def verification_review(request, pk):
    verification = get_object_or_404(StudentVerification, pk=pk)
    approved = request.POST.get('action') == 'approve'
    remark = (request.POST.get('remark') or '').strip()
    if not approved and not remark:
        messages.error(request, '驳回必须填写原因')
        return redirect('verification_list')
    review_verification(verification, request.user, approved, remark, request)
    messages.success(request, '认证已%s' % ('通过' if approved else '驳回'))
    return redirect('verification_list')


@login_required
def appeal_create(request, pk):
    report = get_object_or_404(Report, pk=pk)
    form = AppealForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            create_appeal(report, request.user, form.cleaned_data['content'], request)
        except ValidationError as exc:
            form.add_error(None, exc.messages[0])
        else:
            messages.success(request, '申诉已提交，管理员会尽快复核')
            return redirect('/')
    return render(request, 'moderation/appeal_form.html', {
        'nav': '', 'report': report, 'form': form, 'snapshot': report_snapshot(report),
    })
