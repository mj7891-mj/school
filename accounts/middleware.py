"""封禁中间件：已封禁用户下一次请求即被踢下线；到期自动恢复。"""
from django.contrib import messages
from django.contrib.auth import logout
from django.utils import timezone


class BanMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and user.status == 'banned':
            if user.banned_until and user.banned_until <= timezone.now():
                user.status = 'normal'
                user.banned_until = None
                user.ban_reason = ''
                user.save(update_fields=['status', 'banned_until', 'ban_reason'])
            else:
                reason = user.ban_reason or '违反平台规范'
                until = user.banned_until.strftime('%Y-%m-%d %H:%M') if user.banned_until else '永久'
                logout(request)
                messages.error(request, '账号已被封禁，原因：%s，到期时间：%s' % (reason, until))
        return self.get_response(request)
