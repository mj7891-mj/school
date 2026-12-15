"""角色与对象级权限校验。视图只调用这里，不在模板写业务判断。"""
from functools import wraps

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from django.contrib import messages


def is_auditor(user):
    return bool(user and user.is_authenticated and user.is_auditor)


def is_admin(user):
    return bool(user and user.is_authenticated and user.is_platform_admin)


def is_verified(user):
    return bool(user and user.is_authenticated and user.is_student_verified)


class RoleRequiredMixin(LoginRequiredMixin):
    """后台视图统一入口：不满足角色直接 403。"""
    roles = ('auditor', 'admin')

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('/accounts/login/?next=%s' % request.path)
        if 'admin' in self.roles and not is_admin(request.user):
            raise PermissionDenied('需要平台管理员权限')
        if self.roles and not is_auditor(request.user):
            raise PermissionDenied('需要审核员权限')
        return super().dispatch(request, *args, **kwargs)


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('/accounts/login/?next=%s' % request.path)
            if 'admin' in roles and not is_admin(request.user):
                raise PermissionDenied('需要平台管理员权限')
            if roles and not is_auditor(request.user):
                raise PermissionDenied('需要审核员权限')
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def verified_required(view):
    """发布、认领、下单需要已认证学生且信用分达标。"""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('/accounts/login/?next=%s' % request.path)
        if not request.user.is_student_verified:
            messages.warning(request, '请先完成校园身份认证后再操作')
            return redirect('/accounts/verify/')
        if request.user.status != 'normal':
            messages.error(request, '账号状态异常，暂时无法发布或交易')
            return redirect('/')
        if request.user.credit_score < 60:
            messages.error(request, '信用分低于 60，已限制发布；如有异议请提交申诉')
            return redirect('/accounts/security/')
        return view(request, *args, **kwargs)
    return wrapper
