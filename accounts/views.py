"""账号视图：注册、登录锁定、校园认证、资料、安全、个人主页。"""
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.forms import (LoginForm, PasswordChangeForm, PasswordResetForm,
                            ProfileForm, RegisterForm, VerificationForm)
from accounts.models import LoginRecord, StudentVerification, User
from accounts.services import ensure_groups
from core.services import get_client_ip, process_image
from notifications.services import notify

LOCK_MINUTES = 15
LOCK_FAILURES = 5


def _safe_next(request):
    nxt = request.POST.get('next') or request.GET.get('next') or ''
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return nxt
    return settings.LOGIN_REDIRECT_URL


def _record_login(request, username, success, user=None):
    LoginRecord.objects.create(
        user=user, username=username[:60], success=success,
        ip=get_client_ip(request),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:255],
    )


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = LoginForm(request.POST or None, request=request)
    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        since = timezone.now() - timedelta(minutes=LOCK_MINUTES)
        failures = LoginRecord.objects.filter(
            username__iexact=username, success=False, created_at__gte=since
        ).count()
        if failures >= LOCK_FAILURES:
            messages.error(request, '连续 %s 次登录失败，账号已锁定 %s 分钟，请稍后再试'
                           % (LOCK_FAILURES, LOCK_MINUTES))
            return render(request, 'accounts/login.html', {'form': form, 'locked': True})

        if form.is_valid():
            user = form.user
            if user.status == 'banned' and user.is_banned:
                _record_login(request, username, False, user)
                until = user.banned_until.strftime('%Y-%m-%d %H:%M') if user.banned_until else '永久'
                messages.error(request, '账号已被封禁，原因：%s，到期时间：%s'
                               % (user.ban_reason or '违反平台规范', until))
            else:
                if user.status == 'banned' and user.banned_until and user.banned_until <= timezone.now():
                    user.status = 'normal'
                    user.banned_until = None
                    user.ban_reason = ''
                    user.save(update_fields=['status', 'banned_until', 'ban_reason'])
                auth_login(request, user)
                _record_login(request, username, True, user)
                messages.success(request, '欢迎回来，%s' % user.display_name)
                return redirect(_safe_next(request))
        else:
            _record_login(request, username, False)
    return render(request, 'accounts/login.html', {'form': form})


def register_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        ensure_groups()
        group = Group.objects.filter(name='student').first()
        if group:
            user.groups.add(group)
        auth_login(request, user)
        _record_login(request, user.username, True, user)
        messages.success(request, '注册成功，已自动登录。请提交校园认证后再发布信息')
        return redirect('verify')
    return render(request, 'accounts/register.html', {'form': form})


@login_required
@require_POST
def logout_view(request):
    auth_logout(request)
    messages.info(request, '已退出登录')
    return redirect('home')


@login_required
def verify_view(request):
    user = request.user
    latest = StudentVerification.objects.filter(user=user).order_by('-created_at').first()
    if user.is_student_verified:
        messages.info(request, '你的校园认证已通过')
        return redirect('profile_edit')
    if latest and latest.status == 'pending':
        return render(request, 'accounts/verify.html', {'latest': latest, 'pending': True})

    form = VerificationForm(request.POST or None, request.FILES or None, user=user)
    if request.method == 'POST' and form.is_valid():
        try:
            evidence = process_image(request.FILES.get('evidence'))
        except ValidationError as exc:
            form.add_error('evidence', exc.messages[0])
        else:
            verification = StudentVerification.objects.create(
                user=user, real_name=form.cleaned_data['real_name'],
                student_no=form.cleaned_data['student_no'], evidence=evidence,
                status='pending',
            )
            recipients = User.objects.filter(
                Q(groups__name__in=['auditor', 'admin']) | Q(is_superuser=True)
            ).distinct()
            for reviewer in recipients:
                notify(reviewer, '新的校园认证待审核',
                       '%s 提交了校园认证材料' % user.display_name,
                       '/moderation/verifications/', verb='verify', actor=user)
            messages.success(request, '认证材料已提交，审核通过后即可发布信息')
            return redirect('verify')
    return render(request, 'accounts/verify.html', {'form': form, 'latest': latest})


@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        user = request.user
        user.nickname = form.cleaned_data['nickname']
        user.campus = form.cleaned_data['campus']
        user.college = form.cleaned_data.get('college', '')
        user.phone = form.cleaned_data.get('phone', '')
        avatar = request.FILES.get('avatar')
        if avatar:
            try:
                user.avatar = process_image(avatar)
            except ValidationError as exc:
                form.add_error('avatar', exc.messages[0])
                return render(request, 'accounts/profile_edit.html', {'form': form})
        user.save()
        messages.success(request, '资料已更新')
        return redirect('user_detail', pk=user.pk)
    return render(request, 'accounts/profile_edit.html', {'form': form})


@login_required
def security_view(request):
    form = PasswordChangeForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        request.user.set_password(form.cleaned_data['new_password1'])
        request.user.save(update_fields=['password'])
        update_session_auth_hash(request, request.user)
        messages.success(request, '密码已修改')
        return redirect('security')
    records = LoginRecord.objects.filter(
        Q(user=request.user) | Q(username=request.user.username)
    ).order_by('-created_at')[:10]
    return render(request, 'accounts/security.html', {'form': form, 'records': records})


def password_reset_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = PasswordResetForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.user.set_password(form.cleaned_data['new_password1'])
        form.user.save(update_fields=['password'])
        messages.success(request, '密码已重置，请使用新密码登录')
        return redirect('login')
    return render(request, 'accounts/password_reset.html', {'form': form})


def user_detail(request, pk):
    target = get_object_or_404(User, pk=pk)
    is_self = request.user.is_authenticated and request.user.pk == target.pk
    show_phone = is_self or (request.user.is_authenticated and request.user.is_platform_admin)
    items = target.lost_found_items.exclude(status__in=['pending', 'rejected', 'banned', 'offline']) \
        .select_related('category').order_by('-created_at')[:6]
    products = target.products.filter(status='active').select_related('category')[:6]
    from market.models import ProductReview
    reviews = ProductReview.objects.filter(ratee=target).select_related('rater', 'order')[:10]
    stats = {
        'items': target.lost_found_items.count(),
        'products': target.products.count(),
        'claims': target.claims.count(),
        'sold': target.products.filter(status='sold').count(),
        'orders': target.sell_orders.filter(status='completed').count(),
        'returned': target.lost_found_items.filter(status='returned').count(),
    }
    return render(request, 'accounts/user_detail.html', {
        'target': target, 'is_self': is_self, 'show_phone': show_phone,
        'items': items, 'products': products, 'reviews': reviews, 'stats': stats,
        'nav': 'profile',
    })
