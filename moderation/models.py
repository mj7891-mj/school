"""内容治理：举报、举报图片、申诉、敏感词。"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Report(models.Model):
    TARGET_CHOICES = [
        ('item', '失物信息'),
        ('product', '二手商品'),
        ('user', '用户'),
        ('review', '评价'),
    ]
    REASON_CHOICES = [
        ('fake', '虚假信息'),
        ('illegal', '违法违规'),
        ('abuse', '辱骂攻击'),
        ('porn', '色情低俗'),
        ('fraud', '欺诈交易'),
        ('other', '其他问题'),
    ]
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('processing', '处理中'),
        ('resolved', '已处理'),
        ('dismissed', '已驳回'),
    ]
    ACTION_CHOICES = [
        ('dismiss', '举报不成立'),
        ('takedown', '违规下架'),
        ('warn', '警告并扣分'),
        ('ban', '封禁用户'),
        ('escalate', '移交管理员'),
    ]

    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                 related_name='reports', verbose_name='举报人')
    target_type = models.CharField('举报对象类型', max_length=12, choices=TARGET_CHOICES)
    target_id = models.CharField('举报对象编号', max_length=40)
    reason_type = models.CharField('举报原因', max_length=12, choices=REASON_CHOICES)
    description = models.CharField('补充说明', max_length=400, blank=True, default='')
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='pending')
    handler = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                blank=True, related_name='handled_reports', verbose_name='处理人')
    handled_at = models.DateTimeField('处理时间', null=True, blank=True)
    result_action = models.CharField('处置动作', max_length=12, choices=ACTION_CHOICES,
                                     blank=True, default='')
    result_remark = models.CharField('处理说明', max_length=200, blank=True, default='')
    created_at = models.DateTimeField('举报时间', default=timezone.now)

    class Meta:
        db_table = 'md_report'
        verbose_name = verbose_name_plural = '举报'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'created_at'], name='idx_report_status_time'),
            models.Index(fields=['target_type', 'target_id'], name='idx_report_target'),
        ]

    def __str__(self):
        return '#%s %s %s' % (self.pk, self.get_target_type_display(), self.get_reason_type_display())


class ReportImage(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='images',
                               verbose_name='举报')
    image = models.ImageField('凭证图片', upload_to='reports/%Y/%m/')

    class Meta:
        db_table = 'md_report_image'
        verbose_name = verbose_name_plural = '举报图片'


class Appeal(models.Model):
    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('approved', '申诉通过'),
        ('rejected', '申诉驳回'),
    ]

    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='appeals',
                               verbose_name='关联举报')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name='appeals', verbose_name='申诉人')
    content = models.TextField('申诉说明', max_length=500)
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='pending')
    handler = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                blank=True, related_name='handled_appeals', verbose_name='处理人')
    handled_at = models.DateTimeField('处理时间', null=True, blank=True)
    result = models.CharField('处理结果', max_length=200, blank=True, default='')
    created_at = models.DateTimeField('提交时间', default=timezone.now)

    class Meta:
        db_table = 'md_appeal'
        verbose_name = verbose_name_plural = '申诉'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'status'], name='idx_appeal_user_status')]

    def __str__(self):
        return '%s %s' % (self.user.display_name, self.get_status_display())


class SensitiveWord(models.Model):
    LEVEL_CHOICES = [('block', '拦截词'), ('warn', '警告词')]

    word = models.CharField('敏感词', max_length=40, unique=True)
    level = models.CharField('级别', max_length=10, choices=LEVEL_CHOICES, default='warn')
    is_active = models.BooleanField('启用', default=True)
    created_at = models.DateTimeField('创建时间', default=timezone.now)

    class Meta:
        db_table = 'md_sensitive_word'
        verbose_name = verbose_name_plural = '敏感词'
        ordering = ['level', 'word']

    def __str__(self):
        return '%s(%s)' % (self.word, self.get_level_display())
