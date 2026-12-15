"""全站模板上下文：未读通知、角色标记与平台配置。"""
from notifications.models import Notification


def site(request):
    user = getattr(request, 'user', None)
    unread_count = 0
    if user is not None and user.is_authenticated:
        unread_count = Notification.objects.filter(recipient=user, is_read=False).count()
    return {
        'unread_count': unread_count,
        'is_auditor': bool(user and user.is_authenticated and user.is_auditor),
        'is_admin': bool(user and user.is_authenticated and user.is_platform_admin),
        'can_publish': bool(user and user.is_authenticated and user.can_publish),
        'site_name': '拾光',
    }
