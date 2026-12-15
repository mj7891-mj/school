"""二手市场：商品、图片与评价。"""
from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import Category


class Product(models.Model):
    CONDITION_CHOICES = [
        ('new', '全新'),
        ('like_new', '几乎全新'),
        ('good', '轻微使用'),
        ('fair', '明显使用'),
    ]
    STATUS_CHOICES = [
        ('draft', '草稿'),
        ('pending', '待审核'),
        ('active', '在售'),
        ('reserved', '已预定'),
        ('trading', '交易中'),
        ('sold', '已售出'),
        ('offline', '已下架'),
        ('banned', '违规下架'),
        ('expired', '已过期'),
        ('rejected', '已驳回'),
    ]
    REVIEW_CHOICES = [
        ('pending', '待审核'),
        ('approved', '审核通过'),
        ('rejected', '审核驳回'),
    ]

    title = models.CharField('商品名称', max_length=60)
    description = models.TextField('商品描述')
    price = models.DecimalField('价格', max_digits=10, decimal_places=2)
    original_price = models.DecimalField('原价', max_digits=10, decimal_places=2,
                                         null=True, blank=True)
    condition = models.CharField('成色', max_length=12, choices=CONDITION_CHOICES, default='good')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products',
                                 verbose_name='分类', limit_choices_to={'scope': 'market'})
    campus = models.CharField('校区', max_length=30)
    trade_location = models.CharField('交易地点', max_length=80, blank=True, default='')
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                               related_name='products', verbose_name='卖家')
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='pending')
    review_status = models.CharField('审核状态', max_length=12, choices=REVIEW_CHOICES, default='pending')
    prev_status = models.CharField('下架前状态', max_length=12, blank=True, default='')
    reject_reason = models.CharField('驳回原因', max_length=200, blank=True, default='')
    banned_reason = models.CharField('违规原因', max_length=200, blank=True, default='')
    view_count = models.PositiveIntegerField('浏览量', default=0)
    favorite_count = models.PositiveIntegerField('收藏数', default=0)
    sold_at = models.DateTimeField('售出时间', null=True, blank=True)
    expires_at = models.DateTimeField('过期时间', null=True, blank=True)
    created_at = models.DateTimeField('上架时间', default=timezone.now)
    updated_at = models.DateTimeField('更新时间', default=timezone.now)

    class Meta:
        db_table = 'mk_product'
        verbose_name = verbose_name_plural = '二手商品'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'category', 'campus'], name='idx_pd_status_cat_campus'),
            models.Index(fields=['seller'], name='idx_pd_seller'),
            models.Index(fields=['price'], name='idx_pd_price'),
            models.Index(fields=['created_at'], name='idx_pd_created'),
        ]

    def __str__(self):
        return self.title

    @property
    def cover(self):
        first = self.images.first() if hasattr(self, 'images') else None
        return first.image if first else None

    @property
    def cover_url(self):
        return self.cover.url if self.cover else ''

    @property
    def status_pill(self):
        return {
            'pending': 'pending', 'active': 'active', 'reserved': 'reserved',
            'trading': 'trading', 'sold': 'sold', 'offline': 'offline',
            'banned': 'banned', 'expired': 'expired', 'rejected': 'rejected',
        }.get(self.status, 'neutral')


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images',
                                verbose_name='商品')
    image = models.ImageField('图片', upload_to='market/%Y/%m/')
    sort = models.IntegerField('排序', default=0)

    class Meta:
        db_table = 'mk_product_image'
        verbose_name = verbose_name_plural = '商品图片'
        ordering = ['sort', 'id']
        indexes = [models.Index(fields=['product', 'sort'], name='idx_pd_image_product')]


class ProductReview(models.Model):
    order = models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='reviews',
                              verbose_name='订单')
    rater = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name='given_reviews', verbose_name='评价人')
    ratee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name='received_reviews', verbose_name='被评价人')
    score = models.PositiveSmallIntegerField('星级', default=5)
    tags = models.CharField('标签', max_length=100, blank=True, default='')
    content = models.CharField('评价内容', max_length=200, blank=True, default='')
    is_anonymous = models.BooleanField('匿名评价', default=False)
    reply = models.CharField('卖家回复', max_length=200, blank=True, default='')
    created_at = models.DateTimeField('评价时间', default=timezone.now)

    class Meta:
        db_table = 'mk_product_review'
        verbose_name = verbose_name_plural = '商品评价'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['order', 'rater'], name='uniq_review_order_rater'),
        ]
        indexes = [models.Index(fields=['ratee'], name='idx_review_ratee')]

    def __str__(self):
        return '%s 评价 %s' % (self.rater.display_name, self.ratee.display_name)

    @property
    def tag_list(self):
        return [t for t in self.tags.split(',') if t]
