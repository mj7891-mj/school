"""账号服务：分组、信用分、封禁/解封、认证审核。"""
from datetime import timedelta

from django.contrib.auth.models import Group
from django.utils import timezone

from accounts.models import StudentVerification, UserBan
from core.services import log_operation
from notifications.services import notify


def ensure_groups():
    for name, label in (('student', '学生用户'), ('auditor', '审核员'), ('admin', '平台管理员')):
        Group.objects.get_or_create(name=name)


def adjust_credit(user, delta, reason, operator=None, request=None):
    before = user.credit_score
    user.credit_score = max(0, min(150, user.credit_score + delta))
    user.save(update_fields=['credit_score'])
    log_operation(operator or user, '调整信用分 %s%s' % ('+' if delta >= 0 else '', delta),
                  'user', user.pk, {'credit_score': before}, {'credit_score': user.credit_score,
                                                               'reason': reason}, request)
    return user.credit_score


def ban_user(user, operator, days, reason, report_id=None, request=None):
    until = timezone.now() + timedelta(days=days) if days else None
    before = {'status': user.status, 'banned_until': str(user.banned_until or '')}
    user.status = 'banned'
    user.banned_until = until
    user.ban_reason = reason[:200]
    user.save(update_fields=['status', 'banned_until', 'ban_reason'])
    UserBan.objects.create(user=user, operator=operator, reason=reason,
                           end_at=until, is_active=True, report_id=report_id)
    log_operation(operator, '封禁用户', 'user', user.pk, before,
                  {'status': 'banned', 'banned_until': str(until or ''), 'reason': reason}, request)
    notify(user, '账号已被封禁', '原因：%s；到期：%s' % (
        reason, until.strftime('%Y-%m-%d %H:%M') if until else '永久'), '/accounts/login/',
        verb='ban', actor=operator, target_type='user', target_id=user.pk)
    return until


def unban_user(user, operator, request=None):
    before = {'status': user.status, 'banned_until': str(user.banned_until or '')}
    user.status = 'normal'
    user.banned_until = None
    user.ban_reason = ''
    user.save(update_fields=['status', 'banned_until', 'ban_reason'])
    UserBan.objects.filter(user=user, is_active=True).update(is_active=False)
    log_operation(operator, '解除封禁', 'user', user.pk, before, {'status': 'normal'}, request)
    notify(user, '账号封禁已解除', '你现在可以正常使用平台功能。', '/', verb='unban', actor=operator)


def review_verification(verification, reviewer, approved, remark='', request=None):
    verification.status = 'approved' if approved else 'rejected'
    verification.reviewer = reviewer
    verification.reviewed_at = timezone.now()
    verification.remark = remark[:200]
    verification.save(update_fields=['status', 'reviewer', 'reviewed_at', 'remark'])
    user = verification.user
    if approved:
        user.is_student_verified = True
        user.student_no = verification.student_no
        user.save(update_fields=['is_student_verified', 'student_no'])
    log_operation(reviewer, '校园认证通过' if approved else '校园认证驳回',
                  'student_verification', verification.pk,
                  {'status': 'pending'}, {'status': verification.status, 'remark': remark}, request)
    notify(user, '校园认证%s' % ('已通过' if approved else '被驳回'),
           remark or ('认证通过，现在可以发布信息了' if approved else '请核对材料后重新提交'),
           '/accounts/verify/', verb='verify', actor=reviewer)
    return verification
