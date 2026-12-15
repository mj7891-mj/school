"""全局模板上下文：当前用户、未读通知数、下拉选项"""
from .constants import META
from .models import Notification, User


def shell(request):
    uid = request.session.get('uid')
    me = User.objects.filter(id=uid).first() if uid else None
    unread = 0
    if me:
        unread = Notification.objects.filter(user=me, read=False).count()
    return {
        'me': me,
        'unread_count': unread,
        'META': META,
    }
