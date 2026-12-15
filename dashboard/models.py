"""数据看板：按日预聚合统计。"""
from django.db import models


class DailyStat(models.Model):
    date = models.DateField('日期')
    campus = models.CharField('校区', max_length=30, blank=True, default='')
    publish_count = models.PositiveIntegerField('发布量', default=0)
    claim_count = models.PositiveIntegerField('认领申请', default=0)
    return_count = models.PositiveIntegerField('归还数', default=0)
    order_count = models.PositiveIntegerField('成交单数', default=0)
    gmv = models.DecimalField('成交额', max_digits=12, decimal_places=2, default=0)
    new_users = models.PositiveIntegerField('新增用户', default=0)
    report_count = models.PositiveIntegerField('举报数', default=0)

    class Meta:
        db_table = 'ds_daily_stat'
        verbose_name = verbose_name_plural = '每日统计'
        ordering = ['-date', 'campus']
        constraints = [
            models.UniqueConstraint(fields=['date', 'campus'], name='uniq_daily_date_campus'),
        ]
        indexes = [models.Index(fields=['date'], name='idx_daily_date')]

    def __str__(self):
        return '%s %s' % (self.date, self.campus or '全部')
