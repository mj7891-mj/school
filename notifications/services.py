"""通知发送服务：同步落库，带 3 次重试，失败写日志（可平滑替换为 Celery 任务）。"""
import logging

from notifications.models import Notification

logger = logging.getLogger(__name__)


def notify(recipient, title, content='', url='', verb='system', actor=None,
           target_type='', target_id='', retries=3):
    if recipient is None:
        return None
    last_error = None
    for attempt in range(retries):
        try:
            return Notification.objects.create(
                recipient=recipient,
                actor=actor if getattr(actor, 'is_authenticated', False) else None,
                verb=verb,
                target_type=target_type or '',
                target_id=str(target_id or ''),
                title=title[:100],
                content=(content or '')[:300],
                url=(url or '')[:200],
            )
        except Exception as exc:  # noqa: BLE001 - 通知失败不能影响主流程
            last_error = exc
            logger.warning('通知发送失败 attempt=%s recipient=%s error=%s',
                           attempt + 1, getattr(recipient, 'pk', None), exc)
    logger.error('通知发送最终失败 recipient=%s error=%s', getattr(recipient, 'pk', None), last_error)
    return None


def notify_many(recipients, **kwargs):
    return [notify(user, **kwargs) for user in recipients]
