"""失物招领状态机：所有状态变更只能经由这里的显式动作函数。"""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core.models import SystemConfig
from core.services import log_operation
from lostfound.models import ClaimApplication, LostFoundItem
from notifications.services import notify


def review_enabled():
    return SystemConfig.get_bool('REVIEW_BEFORE_PUBLISH', settings.REVIEW_BEFORE_PUBLISH)


def review_item(item, reviewer, approved, reason='', request=None):
    with transaction.atomic():
        item = LostFoundItem.objects.select_for_update().get(pk=item.pk)
        before = {'status': item.status, 'review_status': item.review_status}
        if approved:
            item.status = 'active'
            item.review_status = 'approved'
            item.reject_reason = ''
        else:
            item.status = 'rejected'
            item.review_status = 'rejected'
            item.reject_reason = reason[:200]
        item.save(update_fields=['status', 'review_status', 'reject_reason', 'updated_at'])
        log_operation(reviewer, '失物信息审核通过' if approved else '失物信息审核驳回',
                      'lostfound_item', item.pk, before,
                      {'status': item.status, 'reason': reason}, request)
        notify(item.publisher, '失物信息%s' % ('审核通过' if approved else '审核驳回'),
               item.title if approved else ('%s：%s' % (item.title, reason)),
               '/lost-found/%s/' % item.pk, verb='review', actor=reviewer)
    return item


def apply_claim(item, applicant, proof_text, evidences, request=None):
    if len(proof_text.strip()) < 20:
        raise ValidationError('认领说明不能少于 20 字')
    with transaction.atomic():
        item = LostFoundItem.objects.select_for_update().get(pk=item.pk)
        if item.publisher_id == applicant.pk:
            raise ValidationError('不能认领自己发布的信息')
        if item.status != 'active':
            raise ValidationError('该信息当前不可申请认领')
        if item.claims.filter(applicant=applicant, status__in=['pending', 'approved', 'completed']).exists():
            raise ValidationError('你对这条信息已有进行中的认领申请')
        claim = ClaimApplication.objects.create(
            item=item, applicant=applicant, proof_text=proof_text.strip()[:500],
        )
        for index, image in enumerate(evidences or []):
            claim.evidences.create(image=image, sort=index)
        item.claim_count = item.claims.count()
        item.save(update_fields=['claim_count', 'updated_at'])
        log_operation(applicant, '提交认领申请', 'claim', claim.pk,
                      {}, {'item': item.pk, 'status': 'pending'}, request)
        notify(item.publisher, '收到新的认领申请',
               '%s 申请认领《%s》，请及时审批' % (applicant.display_name, item.title),
               '/claims/%s/' % claim.pk, verb='claim', actor=applicant,
               target_type='claim', target_id=claim.pk)
    return claim


def review_claim(claim, reviewer, approved, reason='', request=None):
    with transaction.atomic():
        claim = ClaimApplication.objects.select_for_update().select_related('item', 'applicant').get(pk=claim.pk)
        item = LostFoundItem.objects.select_for_update().get(pk=claim.item_id)
        if claim.status != 'pending':
            raise ValidationError('该申请已处理，不能重复审批')
        before = {'claim_status': claim.status, 'item_status': item.status}
        if approved:
            claim.status = 'approved'
            claim.reviewed_by = reviewer
            claim.reviewed_at = timezone.now()
            claim.reject_reason = ''
            item.status = 'claiming'
            item.save(update_fields=['status', 'updated_at'])
            others = item.claims.filter(status='pending').exclude(pk=claim.pk)
            for other in others:
                other.status = 'rejected'
                other.reviewed_by = reviewer
                other.reviewed_at = timezone.now()
                other.reject_reason = '该物品已确定认领人'
                other.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'reject_reason'])
                notify(other.applicant, '认领申请未通过',
                       '《%s》已由其他同学认领' % item.title, '/my/claims/', verb='claim', actor=reviewer)
            notify(claim.applicant, '认领申请已通过',
                   '请与发布者约定时间完成交接：《%s》' % item.title,
                   '/claims/%s/handover/' % claim.pk, verb='claim', actor=reviewer)
        else:
            if not reason.strip():
                raise ValidationError('驳回认领必须填写理由')
            claim.status = 'rejected'
            claim.reviewed_by = reviewer
            claim.reviewed_at = timezone.now()
            claim.reject_reason = reason[:200]
            if item.status == 'claiming' and not item.claims.filter(status='approved').exists():
                item.status = 'active'
                item.save(update_fields=['status', 'updated_at'])
        claim.save()
        log_operation(reviewer, '通过认领申请' if approved else '驳回认领申请',
                      'claim', claim.pk, before,
                      {'claim_status': claim.status, 'reason': reason}, request)
    return claim


def confirm_handover(claim, user, location='', request=None):
    with transaction.atomic():
        claim = ClaimApplication.objects.select_for_update().select_related('item').get(pk=claim.pk)
        item = LostFoundItem.objects.select_for_update().get(pk=claim.item_id)
        if claim.status != 'approved':
            raise ValidationError('只有已通过的认领申请可以确认交接')
        if user.pk == item.publisher_id:
            claim.publisher_confirmed = True
        elif user.pk == claim.applicant_id:
            claim.claimant_confirmed = True
        else:
            raise ValidationError('无权确认该交接')
        if location:
            claim.handover_location = location[:80]
        if item.status == 'claiming':
            item.status = 'handover'
            item.save(update_fields=['status', 'updated_at'])
        if claim.publisher_confirmed and claim.claimant_confirmed:
            claim.status = 'completed'
            claim.handover_at = timezone.now()
            item.status = 'returned'
            item.save(update_fields=['status', 'updated_at'])
            notify(claim.applicant, '物品已归还',
                   '《%s》交接完成，感谢使用平台' % item.title, '/lost-found/%s/' % item.pk,
                   verb='handover', actor=user)
            notify(item.publisher, '物品已归还',
                   '《%s》交接完成' % item.title, '/lost-found/%s/' % item.pk,
                   verb='handover', actor=user)
        else:
            other = item.publisher if user.pk == claim.applicant_id else claim.applicant
            notify(other, '对方已确认交接',
                   '请在交接页确认：《%s》' % item.title, '/claims/%s/handover/' % claim.pk,
                   verb='handover', actor=user)
        claim.updated_at = timezone.now()
        claim.save()
        log_operation(user, '确认交接' if claim.status != 'completed' else '完成归还',
                      'claim', claim.pk, {}, {'status': claim.status}, request)
    return claim


def withdraw_claim(claim, user, request=None):
    with transaction.atomic():
        claim = ClaimApplication.objects.select_for_update().get(pk=claim.pk)
        if claim.applicant_id != user.pk:
            raise ValidationError('只能撤回自己的申请')
        if claim.status != 'pending':
            raise ValidationError('只有待审批的申请可以撤回')
        claim.status = 'withdrawn'
        claim.save(update_fields=['status', 'updated_at'])
        log_operation(user, '撤回认领申请', 'claim', claim.pk, {'status': 'pending'},
                      {'status': 'withdrawn'}, request)
        notify(claim.item.publisher, '认领申请已撤回',
               '%s 撤回了对《%s》的认领申请' % (user.display_name, claim.item.title),
               '/lost-found/%s/' % claim.item_id, verb='claim', actor=user)


def close_item(item, operator, request=None):
    with transaction.atomic():
        item = LostFoundItem.objects.select_for_update().get(pk=item.pk)
        if item.status in ('returned', 'closed'):
            raise ValidationError('该信息已结束')
        item.status = 'closed'
        item.save(update_fields=['status', 'updated_at'])
        pending = item.claims.filter(status='pending')
        for claim in pending:
            claim.status = 'rejected'
            claim.reject_reason = '发布者已关闭信息'
            claim.save(update_fields=['status', 'reject_reason', 'updated_at'])
            notify(claim.applicant, '认领申请已自动驳回',
                   '《%s》已被发布者关闭' % item.title, '/my/claims/', verb='claim', actor=operator)
        log_operation(operator, '关闭失物信息', 'lostfound_item', item.pk,
                      {}, {'status': 'closed'}, request)
    return item


def expire_items():
    now = timezone.now()
    rows = LostFoundItem.objects.filter(status__in=['active', 'claiming'], expires_at__lt=now)
    count = 0
    for item in rows:
        item.status = 'expired'
        item.save(update_fields=['status', 'updated_at'])
        notify(item.publisher, '信息已过期', '《%s》已过期，可编辑后重新发布' % item.title,
               '/my/items/', verb='expire')
        count += 1
    return count


def timeout_claims():
    deadline = timezone.now() - timedelta(days=getattr(settings, 'CLAIM_TIMEOUT_DAYS', 7))
    rows = ClaimApplication.objects.filter(status='pending', created_at__lt=deadline).select_related('item', 'applicant')
    count = 0
    for claim in rows:
        claim.status = 'cancelled'
        claim.reject_reason = '超过 7 天未处理，系统自动关闭'
        claim.save(update_fields=['status', 'reject_reason', 'updated_at'])
        notify(claim.applicant, '认领申请超时关闭',
               '《%s》超过 7 天未处理，申请已自动关闭' % claim.item.title, '/my/claims/', verb='claim')
        notify(claim.item.publisher, '认领申请超时关闭',
               '《%s》的认领申请已超时关闭' % claim.item.title, '/my/items/', verb='claim')
        count += 1
    return count
