"""公共基础：校区、分类、公告、系统配置、操作日志、收藏。"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Campus(models.Model):
    name = models.CharField('校区名称', max_length=30)
    code = models.CharField('校区编码', max_length=20, unique=True)
    address = models.CharField('地址', max_length=120, blank=True, default='')
    is_active = models.BooleanField('启用', default=True)
    sort = models.IntegerField('排序', default=0)

    class Meta:
        db_table = 'base_campus'
        verbose_name = verbose_name_plural = '校区'
        ordering = ['sort', 'id']

    def __str__(self):
        return self.name


class Category(models.Model):
    SCOPE_CHOICES = [('lostfound', '失物招领'), ('market', '二手市场')]

    scope = models.CharField('业务范围', max_length=12, choices=SCOPE_CHOICES)
    name = models.CharField('分类名称', max_length=30)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True,
                               related_name='children', verbose_name='上级分类')
    icon = models.CharField('图标', max_length=20, blank=True, default='')
    sort = models.IntegerField('排序', default=0)
    is_active = models.BooleanField('启用', default=True)

    class Meta:
        db_table = 'base_category'
        verbose_name = verbose_name_plural = '分类'
        ordering = ['scope', 'sort', 'id']
        constraints = [
            models.UniqueConstraint(fields=['scope', 'parent', 'name'], name='uniq_category_scope_parent_name'),
        ]
        indexes = [models.Index(fields=['scope', 'parent'], name='idx_category_scope_parent')]

    def __str__(self):
        return '%s / %s' % (self.get_scope_display(), self.name)


class Announcement(models.Model):
    title = models.CharField('标题', max_length=100)
    content = models.TextField('内容')
    is_active = models.BooleanField('启用', default=True)
    start_at = models.DateTimeField('开始时间', default=timezone.now)
    end_at = models.DateTimeField('结束时间', null=True, blank=True)
    created_at = models.DateTimeField('创建时间', default=timezone.now)

    class Meta:
        db_table = 'base_announcement'
        verbose_name = verbose_name_plural = '公告'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['is_active', 'start_at'], name='idx_announce_active')]

    def __str__(self):
        return self.title


class SystemConfig(models.Model):
    key = models.CharField('配置键', max_length=60, unique=True)
    value = models.CharField('配置值', max_length=200)
    description = models.CharField('说明', max_length=200, blank=True, default='')

    class Meta:
        db_table = 'base_system_config'
        verbose_name = verbose_name_plural = '系统配置'

    def __str__(self):
        return '%s=%s' % (self.key, self.value)

    @classmethod
    def get(cls, key, default=None):
        row = cls.objects.filter(key=key).first()
        return row.value if row else default

    @classmethod
    def get_bool(cls, key, default=False):
        val = cls.get(key)
        if val is None:
            return default
        return str(val).lower() in ('1', 'true', 'yes', 'on')

    @classmethod
    def set(cls, key, value, description=''):
        obj, _ = cls.objects.update_or_create(
            key=key, defaults={'value': str(value), 'description': description}
        )
        return obj


class OperationLog(models.Model):
    """所有审核、下架、封禁、配置修改等敏感操作的审计日志。"""
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                              blank=True, related_name='operation_logs', verbose_name='操作人')
    action = models.CharField('动作', max_length=60)
    target_type = models.CharField('对象类型', max_length=30, blank=True, default='')
    target_id = models.CharField('对象编号', max_length=40, blank=True, default='')
    before = models.JSONField('变更前', default=dict, blank=True)
    after = models.JSONField('变更后', default=dict, blank=True)
    ip = models.CharField('IP', max_length=45, blank=True, default='')
    ua = models.CharField('User-Agent', max_length=255, blank=True, default='')
    created_at = models.DateTimeField('时间', default=timezone.now)

    class Meta:
        db_table = 'base_operation_log'
        verbose_name = verbose_name_plural = '操作日志'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['target_type', 'target_id'], name='idx_log_target'),
            models.Index(fields=['created_at'], name='idx_log_created'),
        ]

    def __str__(self):
        return '%s %s' % (self.actor, self.action)


class Favorite(models.Model):
    TARGET_CHOICES = [('item', '失物信息'), ('product', '二手商品')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name='favorites', verbose_name='用户')
    target_type = models.CharField('对象类型', max_length=12, choices=TARGET_CHOICES)
    target_id = models.PositiveIntegerField('对象编号')
    created_at = models.DateTimeField('收藏时间', default=timezone.now)

    class Meta:
        db_table = 'base_favorite'
        verbose_name = verbose_name_plural = '收藏'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['user', 'target_type', 'target_id'], name='uniq_favorite_target'),
        ]
        indexes = [models.Index(fields=['target_type', 'target_id'], name='idx_fav_target')]

    def __str__(self):
        return '%s %s:%s' % (self.user, self.target_type, self.target_id)
