"""账号、校园认证、封禁与登录记录。"""
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    """校园用户：在 Django 内置用户上补充校园身份与信用字段。"""
    STATUS_CHOICES = [
        ('normal', '正常'),
        ('muted', '禁言'),
        ('banned', '封禁'),
    ]

    nickname = models.CharField('昵称', max_length=32, blank=True, default='')
    student_no = models.CharField('学号', max_length=20, unique=True, null=True, blank=True)
    campus = models.CharField('校区', max_length=30, blank=True, default='')
    college = models.CharField('院系', max_length=60, blank=True, default='')
    phone = models.CharField('手机号', max_length=20, blank=True, default='')
    avatar = models.ImageField('头像', upload_to='avatars/%Y/%m/', blank=True, null=True)
    is_student_verified = models.BooleanField('校园认证通过', default=False)
    credit_score = models.IntegerField('信用分', default=100)
    status = models.CharField('账号状态', max_length=10, choices=STATUS_CHOICES, default='normal')
    banned_until = models.DateTimeField('封禁到期', null=True, blank=True)
    ban_reason = models.CharField('封禁原因', max_length=200, blank=True, default='')
    created_at = models.DateTimeField('注册时间', default=timezone.now)

    class Meta:
        db_table = 'sys_user'
        verbose_name = verbose_name_plural = '用户'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'campus'], name='idx_user_status_campus'),
        ]

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        return self.nickname or self.username

    @property
    def initial(self):
        return self.display_name[:1].upper()

    @property
    def is_auditor(self):
        return self.is_authenticated and (
            self.is_superuser or self.groups.filter(name__in=['auditor', 'admin']).exists()
        )

    @property
    def is_platform_admin(self):
        return self.is_authenticated and (
            self.is_superuser or self.groups.filter(name='admin').exists()
        )

    @property
    def is_banned(self):
        if self.status != 'banned':
            return False
        if self.banned_until and self.banned_until <= timezone.now():
            return False
        return True

    @property
    def can_publish(self):
        return (
            self.is_authenticated
            and self.is_student_verified
            and self.status == 'normal'
            and self.credit_score >= 60
        )

    def save(self, *args, **kwargs):
        if not self.nickname:
            self.nickname = self.username
        super().save(*args, **kwargs)


class StudentVerification(models.Model):
    """校园身份认证申请，允许驳回后重新提交。"""
    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('approved', '已通过'),
        ('rejected', '已驳回'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='verifications',
                             verbose_name='申请人')
    real_name = models.CharField('真实姓名', max_length=30)
    student_no = models.CharField('学号', max_length=20)
    evidence = models.ImageField('学生证照片', upload_to='verifications/%Y/%m/', blank=True, null=True)
    status = models.CharField('状态', max_length=10, choices=STATUS_CHOICES, default='pending')
    reviewer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='reviewed_verifications', verbose_name='审核人')
    reviewed_at = models.DateTimeField('审核时间', null=True, blank=True)
    remark = models.CharField('审核意见', max_length=200, blank=True, default='')
    created_at = models.DateTimeField('提交时间', default=timezone.now)

    class Meta:
        db_table = 'sys_student_verification'
        verbose_name = verbose_name_plural = '校园认证'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'status'], name='idx_verify_user_status')]

    def __str__(self):
        return '%s %s' % (self.user.display_name, self.get_status_display())

    @property
    def evidence_url(self):
        return self.evidence.url if self.evidence else ''


class UserBan(models.Model):
    """封禁记录，保留历史。"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bans',
                             verbose_name='被封禁用户')
    operator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True,
                                 related_name='issued_bans', verbose_name='操作人')
    reason = models.CharField('封禁原因', max_length=200)
    start_at = models.DateTimeField('开始时间', default=timezone.now)
    end_at = models.DateTimeField('到期时间', null=True, blank=True)
    is_active = models.BooleanField('是否生效', default=True)
    report_id = models.PositiveIntegerField('关联举报', null=True, blank=True)
    created_at = models.DateTimeField('创建时间', default=timezone.now)

    class Meta:
        db_table = 'sys_user_ban'
        verbose_name = verbose_name_plural = '封禁记录'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'is_active'], name='idx_ban_user_active')]

    def __str__(self):
        return '%s %s' % (self.user.display_name, self.reason)


class LoginRecord(models.Model):
    """登录尝试记录，用于失败锁定与登录安全页。"""
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='login_records', verbose_name='用户')
    username = models.CharField('登录名', max_length=60, blank=True, default='')
    ip = models.CharField('IP', max_length=45, blank=True, default='')
    user_agent = models.CharField('UA', max_length=255, blank=True, default='')
    success = models.BooleanField('是否成功', default=False)
    created_at = models.DateTimeField('时间', default=timezone.now)

    class Meta:
        db_table = 'sys_login_record'
        verbose_name = verbose_name_plural = '登录记录'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'created_at'], name='idx_login_user_time')]
