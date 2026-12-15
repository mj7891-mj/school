"""站内通知。"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name='notifications', verbose_name='接收人')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                              blank=True, related_name='sent_notifications', verbose_name='触发人')
    verb = models.CharField('动作', max_length=30, blank=True, default='system')
    target_type = models.CharField('对象类型', max_length=30, blank=True, default='')
    target_id = models.CharField('对象编号', max_length=40, blank=True, default='')
    title = models.CharField('标题', max_length=100)
    content = models.CharField('内容', max_length=300, blank=True, default='')
    url = models.CharField('跳转链接', max_length=200, blank=True, default='')
    is_read = models.BooleanField('已读', default=False)
    read_at = models.DateTimeField('阅读时间', null=True, blank=True)
    created_at = models.DateTimeField('时间', default=timezone.now)

    class Meta:
        db_table = 'sys_notification'
        verbose_name = verbose_name_plural = '站内通知'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read'], name='idx_notice_user_read'),
            models.Index(fields=['created_at'], name='idx_notice_created'),
        ]

    def __str__(self):
        return self.title
