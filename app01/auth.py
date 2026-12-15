"""登录态与权限装饰器（基于 Django session，不用 auth 表）"""
from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect

from .models import User


def current_user(request):
    """从 session 取当前登录用户"""
    uid = request.session.get('uid')
    if not uid:
        return None
    user = User.objects.filter(id=uid).first()
    if not user:
        request.session.flush()
        return None
    if user.banned:
        request.session.flush()
        return None
    return user


def login_required(view):
    """未登录跳登录页，登录后把用户挂到 request.app_user"""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = current_user(request)
        if not user:
            messages.info(request, '请先登录后再访问')
            return redirect('login')
        request.app_user = user
        return view(request, *args, **kwargs)
    return wrapper


def admin_required(view):
    """仅管理员可进"""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = current_user(request)
        if not user:
            return redirect('login')
        if user.role != 'admin':
            messages.error(request, '该页面仅管理员可访问')
            return redirect('dashboard')
        request.app_user = user
        return view(request, *args, **kwargs)
    return wrapper
