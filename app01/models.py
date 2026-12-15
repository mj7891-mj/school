"""数据模型：用户、失物信息、认领申请、二手商品、订单、举报、通知、登录令牌

说明：主键沿用原系统的短 ID（u1 / i0001 / g0001 / c0001 / o0001 / r0001），
这样从 db.json 迁移数据后，前端、URL 与历史数据都能对得上。
日志（logs）保存为 JSON 数组，形如
[{"at": "...", "by": "张三", "byId": "u1", "action": "发布信息", "note": "提交寻物登记"}]
"""
from django.db import models
from django.utils import timezone


class User(models.Model):
    """平台用户（独立于 django.contrib.auth，登录用 X-Token 令牌）"""
    ROLE_CHOICES = [('user', '普通用户'), ('admin', '管理员')]

    id = models.CharField('用户编号', max_length=16, primary_key=True)
    name = models.CharField('用户名', max_length=32, unique=True)
    password = models.CharField('密码哈希', max_length=128)
    role = models.CharField('角色', max_length=10, choices=ROLE_CHOICES, default='user')
    campus = models.CharField('所属校区', max_length=20, blank=True, default='')
    banned = models.BooleanField('是否封禁', default=False)
    phone = models.CharField('联系电话', max_length=20, blank=True, default='')
    created_at = models.DateTimeField('注册时间', default=timezone.now)

    class Meta:
        db_table = 'sys_user'
        verbose_name = verbose_name_plural = '用户'
        ordering = ['created_at']

    def __str__(self):
        return '%s(%s)' % (self.name, self.id)


class Item(models.Model):
    """失物招领信息：lost=寻物，found=招领"""
    TYPE_CHOICES = [('lost', '寻物'), ('found', '招领')]
    STATUS_CHOICES = [('open', '寻找中'), ('claimed', '认领处理中'),
                      ('completed', '已完成'), ('removed', '已下架')]

    id = models.CharField('信息编号', max_length=16, primary_key=True)
    type = models.CharField('类型', max_length=10, choices=TYPE_CHOICES, default='lost')
    title = models.CharField('标题', max_length=60)
    category = models.CharField('物品分类', max_length=20)
    campus = models.CharField('校区', max_length=20)
    place = models.CharField('地点', max_length=60)
    event_time = models.CharField('发生时间', max_length=20, blank=True, default='')
    description = models.TextField('详细描述')
    contact = models.CharField('联系方式', max_length=60, blank=True, default='')
    image = models.TextField('图片(base64)', blank=True, default='')
    reward = models.CharField('酬谢', max_length=20, blank=True, default='')
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='items',
                              verbose_name='发布者')
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='open')
    prev_status = models.CharField('下架前状态', max_length=12, blank=True, default='')
    views = models.IntegerField('浏览量', default=0)
    created_at = models.DateTimeField('发布时间', default=timezone.now)
    logs = models.JSONField('操作日志', default=list, blank=True)

    class Meta:
        db_table = 'biz_item'
        verbose_name = verbose_name_plural = '失物信息'
        ordering = ['-created_at']

    def __str__(self):
        return '%s %s' % (self.get_type_display(), self.title)


class Claim(models.Model):
    """认领申请"""
    STATUS_CHOICES = [('pending', '待审批'), ('approved', '已通过'),
                      ('rejected', '已驳回'), ('completed', '已完成')]

    id = models.CharField('申请编号', max_length=16, primary_key=True)
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='claims',
                             verbose_name='失物信息')
    applicant = models.ForeignKey(User, on_delete=models.CASCADE, related_name='claims',
                                  verbose_name='申请人')
    message = models.CharField('认领说明', max_length=400)
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField('申请时间', default=timezone.now)
    logs = models.JSONField('操作日志', default=list, blank=True)

    class Meta:
        db_table = 'biz_claim'
        verbose_name = verbose_name_plural = '认领申请'
        ordering = ['-created_at']

    def __str__(self):
        return '%s → %s' % (self.applicant.name, self.item.title)


class Goods(models.Model):
    """二手商品"""
    STATUS_CHOICES = [('on_sale', '在售'), ('locked', '交易中'),
                      ('sold', '已售出'), ('removed', '已下架')]

    id = models.CharField('商品编号', max_length=16, primary_key=True)
    title = models.CharField('商品名称', max_length=60)
    category = models.CharField('分类', max_length=20)
    campus = models.CharField('校区', max_length=20)
    price = models.FloatField('价格', default=0)
    condition = models.CharField('成色', max_length=20, blank=True, default='')
    description = models.TextField('商品描述')
    image = models.TextField('图片(base64)', blank=True, default='')
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='goods',
                              verbose_name='卖家')
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='on_sale')
    prev_status = models.CharField('下架前状态', max_length=12, blank=True, default='')
    views = models.IntegerField('浏览量', default=0)
    created_at = models.DateTimeField('上架时间', default=timezone.now)
    logs = models.JSONField('操作日志', default=list, blank=True)

    class Meta:
        db_table = 'biz_goods'
        verbose_name = verbose_name_plural = '二手商品'
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class Order(models.Model):
    """二手交易订单"""
    STATUS_CHOICES = [('pending', '待确认'), ('confirmed', '待完成'),
                      ('completed', '已完成'), ('cancelled', '已取消')]

    id = models.CharField('订单编号', max_length=16, primary_key=True)
    goods = models.ForeignKey(Goods, on_delete=models.CASCADE, related_name='orders',
                              verbose_name='商品')
    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='buy_orders',
                              verbose_name='买家')
    seller = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sell_orders',
                               verbose_name='卖家')
    price = models.FloatField('成交价', default=0)
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField('下单时间', default=timezone.now)
    updated_at = models.DateTimeField('更新时间', default=timezone.now)
    logs = models.JSONField('操作日志', default=list, blank=True)

    class Meta:
        db_table = 'biz_order'
        verbose_name = verbose_name_plural = '订单'
        ordering = ['-created_at']

    def __str__(self):
        return '%s %s' % (self.id, self.goods.title)


class Report(models.Model):
    """违规举报：target_type = item / goods"""
    TARGET_CHOICES = [('item', '失物信息'), ('goods', '二手商品')]
    STATUS_CHOICES = [('pending', '待审核'), ('resolved', '已处理'), ('dismissed', '已驳回')]

    id = models.CharField('举报编号', max_length=16, primary_key=True)
    target_type = models.CharField('举报对象类型', max_length=10, choices=TARGET_CHOICES)
    target_id = models.CharField('举报对象编号', max_length=16)
    reporter = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reports',
                                 verbose_name='举报人')
    reason = models.CharField('举报原因', max_length=20)
    detail = models.CharField('补充说明', max_length=400, blank=True, default='')
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField('举报时间', default=timezone.now)
    handled_at = models.DateTimeField('处理时间', null=True, blank=True)
    handler = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='handled_reports', verbose_name='处理人')
    action = models.CharField('处理结果', max_length=20, blank=True, default='')
    note = models.CharField('处理备注', max_length=200, blank=True, default='')

    class Meta:
        db_table = 'biz_report'
        verbose_name = verbose_name_plural = '举报'
        ordering = ['-created_at']

    def __str__(self):
        return '%s %s' % (self.id, self.reason)


class Notification(models.Model):
    """站内通知"""
    id = models.CharField('通知编号', max_length=24, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications',
                             verbose_name='接收人')
    text = models.CharField('内容', max_length=255)
    kind = models.CharField('类型', max_length=12, default='system')
    read = models.BooleanField('是否已读', default=False)
    created_at = models.DateTimeField('时间', default=timezone.now)

    class Meta:
        db_table = 'sys_notification'
        verbose_name = verbose_name_plural = '通知'
        ordering = ['-created_at']

    def __str__(self):
        return self.text


class AuthToken(models.Model):
    """登录令牌：前端放在请求头 X-Token 里"""
    key = models.CharField('令牌', max_length=40, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tokens')
    created_at = models.DateTimeField('签发时间', default=timezone.now)

    class Meta:
        db_table = 'sys_token'
        verbose_name = verbose_name_plural = '登录令牌'

    def __str__(self):
        return self.key[:8]
