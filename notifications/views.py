from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.services import paginate
from notifications.models import Notification


@login_required
def notification_list(request):
    queryset = Notification.objects.filter(recipient=request.user).select_related('actor')
    if request.GET.get('unread') == '1':
        queryset = queryset.filter(is_read=False)
    page = paginate(request, queryset, 15)
    return render(request, 'notifications/list.html', {
        'nav': 'notifications',
        'page_obj': page,
        'rows': page.object_list,
        'unread_only': request.GET.get('unread') == '1',
    })


@login_required
def notification_open(request, pk):
    row = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not row.is_read:
        row.is_read = True
        row.read_at = timezone.now()
        row.save(update_fields=['is_read', 'read_at'])
    return redirect(row.url or '/notifications/')


@login_required
@require_POST
def read_all(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(
        is_read=True, read_at=timezone.now()
    )
    messages.success(request, '已将全部通知标记为已读')
    return redirect('/notifications/')
