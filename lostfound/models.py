"""失物招领：信息、图集、认领申请与凭证。"""
from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import Category


class LostFoundItem(models.Model):
    TYPE_CHOICES = [('lost', '寻物启事'), ('found', '招领启事')]
    STATUS_CHOICES = [
        ('draft', '草稿'),
        ('pending', '待审核'),
        ('active', '展示中'),
        ('claiming', '认领中'),
        ('handover', '待交接'),
        ('returned', '已归还'),
        ('closed', '已关闭'),
        ('rejected', '已驳回'),
        ('expired', '已过期'),
        ('offline', '已下架'),
        ('banned', '违规下架'),
    ]
    REVIEW_CHOICES = [
        ('pending', '待审核'),
        ('approved', '审核通过'),
        ('rejected', '审核驳回'),
    ]
    VISIBILITY_CHOICES = [
        ('public', '所有人可见'),
        ('after_claim', '仅认领通过后可见'),
    ]

    type = models.CharField('类型', max_length=10, choices=TYPE_CHOICES, default='lost')
    title = models.CharField('标题', max_length=60)
    description = models.TextField('详细描述')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='items',
                                 verbose_name='物品分类', limit_choices_to={'scope': 'lostfound'})
    campus = models.CharField('校区', max_length=30)
    location = models.CharField('地点', max_length=80)
    happened_at = models.DateTimeField('丢失/拾获时间', null=True, blank=True)
    storage_place = models.CharField('物品暂存点', max_length=80, blank=True, default='')
    contact = models.CharField('联系方式', max_length=60, blank=True, default='')
    contact_visibility = models.CharField('联系方式可见性', max_length=12,
                                          choices=VISIBILITY_CHOICES, default='public')
    reward = models.CharField('酬谢', max_length=30, blank=True, default='')
    publisher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name='lost_found_items', verbose_name='发布者')
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='pending')
    review_status = models.CharField('审核状态', max_length=12, choices=REVIEW_CHOICES, default='pending')
    prev_status = models.CharField('下架前状态', max_length=12, blank=True, default='')
    reject_reason = models.CharField('驳回原因', max_length=200, blank=True, default='')
    banned_reason = models.CharField('违规原因', max_length=200, blank=True, default='')
    view_count = models.PositiveIntegerField('浏览量', default=0)
    favorite_count = models.PositiveIntegerField('收藏数', default=0)
    claim_count = models.PositiveIntegerField('认领申请数', default=0)
    expires_at = models.DateTimeField('过期时间', null=True, blank=True)
    created_at = models.DateTimeField('发布时间', default=timezone.now)
    updated_at = models.DateTimeField('更新时间', default=timezone.now)

    class Meta:
        db_table = 'lf_item'
        verbose_name = verbose_name_plural = '失物信息'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'type', 'campus'], name='idx_lf_status_type_campus'),
            models.Index(fields=['category'], name='idx_lf_category'),
            models.Index(fields=['happened_at'], name='idx_lf_happened'),
            models.Index(fields=['publisher'], name='idx_lf_publisher'),
        ]

    def __str__(self):
        return '%s %s' % (self.get_type_display(), self.title)

    @property
    def cover(self):
        first = self.images.first() if hasattr(self, 'images') else None
        return first.image if first else None

    @property
    def cover_url(self):
        return self.cover.url if self.cover else ''

    @property
    def is_public(self):
        return self.status in ('active', 'claiming', 'handover', 'returned')

    @property
    def status_pill(self):
        return {
            'pending': 'pending', 'active': 'active', 'claiming': 'claiming',
            'handover': 'handover', 'returned': 'returned', 'closed': 'closed',
            'rejected': 'rejected', 'expired': 'expired', 'offline': 'offline',
            'banned': 'banned',
        }.get(self.status, 'neutral')


class ItemImage(models.Model):
    item = models.ForeignKey(LostFoundItem, on_delete=models.CASCADE, related_name='images',
                             verbose_name='失物信息')
    image = models.ImageField('图片', upload_to='lostfound/%Y/%m/')
    sort = models.IntegerField('排序', default=0)

    class Meta:
        db_table = 'lf_item_image'
        verbose_name = verbose_name_plural = '失物图片'
        ordering = ['sort', 'id']
        indexes = [models.Index(fields=['item', 'sort'], name='idx_lf_image_item')]


class ClaimApplication(models.Model):
    STATUS_CHOICES = [
        ('pending', '待审批'),
        ('approved', '已通过'),
        ('rejected', '已驳回'),
        ('withdrawn', '已撤回'),
        ('cancelled', '已取消'),
        ('completed', '已完成'),
    ]

    item = models.ForeignKey(LostFoundItem, on_delete=models.CASCADE, related_name='claims',
                             verbose_name='失物信息')
    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name='claims', verbose_name='申请人')
    proof_text = models.TextField('认领说明', max_length=500)
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='pending')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name='reviewed_claims',
                                    verbose_name='审批人')
    reviewed_at = models.DateTimeField('审批时间', null=True, blank=True)
    reject_reason = models.CharField('驳回理由', max_length=200, blank=True, default='')
    handover_location = models.CharField('交接地点', max_length=80, blank=True, default='')
    handover_at = models.DateTimeField('交接时间', null=True, blank=True)
    publisher_confirmed = models.BooleanField('发布者已确认', default=False)
    claimant_confirmed = models.BooleanField('申请人已确认', default=False)
    created_at = models.DateTimeField('申请时间', default=timezone.now)
    updated_at = models.DateTimeField('更新时间', default=timezone.now)

    class Meta:
        db_table = 'lf_claim'
        verbose_name = verbose_name_plural = '认领申请'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['item', 'status'], name='idx_claim_item_status'),
            models.Index(fields=['applicant'], name='idx_claim_applicant'),
        ]

    def __str__(self):
        return '%s → %s' % (self.applicant.display_name, self.item.title)

    @property
    def is_finished(self):
        return self.status in ('rejected', 'withdrawn', 'cancelled', 'completed')


class ClaimEvidence(models.Model):
    claim = models.ForeignKey(ClaimApplication, on_delete=models.CASCADE, related_name='evidences',
                              verbose_name='认领申请')
    image = models.ImageField('凭证图片', upload_to='claims/%Y/%m/')
    sort = models.IntegerField('排序', default=0)

    class Meta:
        db_table = 'lf_claim_evidence'
        verbose_name = verbose_name_plural = '认领凭证'
        ordering = ['sort', 'id']
