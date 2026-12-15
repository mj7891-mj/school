"""内容治理服务：举报、处置、申诉、审核与敏感词。"""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.services import adjust_credit, ban_user
from core.models import OperationLog
from core.services import log_operation
from lostfound.models import LostFoundItem
from lostfound.services import review_item
from market.models import Product, ProductReview
from market.services import review_product
from moderation.models import Appeal, Report
from notifications.services import notify

VALID_ACTIONS = ['dismiss', 'takedown', 'warn', 'ban', 'escalate']


def get_target(target_type, target_id):
    """返回举报/申诉关联的业务对象。"""
    if target_type == 'item':
        return LostFoundItem.objects.filter(pk=target_id).first()
    if target_type == 'product':
        return Product.objects.filter(pk=target_id).first()
    if target_type == 'user':
        from accounts.models import User
        return User.objects.filter(pk=target_id).first()
    if target_type == 'review':
        return ProductReview.objects.filter(pk=target_id).first()
    return None


def get_target_owner(target):
    if isinstance(target, (LostFoundItem, Product)):
        return target.publisher if isinstance(target, LostFoundItem) else target.seller
    if isinstance(target, ProductReview):
        return target.rater
    if target is not None and hasattr(target, 'display_name'):
        return target
    return None


def report_snapshot(report):
    target = get_target(report.target_type, report.target_id)
    if isinstance(target, LostFoundItem):
        return {'title': target.title, 'status': target.get_status_display(),
                'url': '/lost-found/%s/' % target.pk, 'extra': target.campus}
    if isinstance(target, Product):
        return {'title': target.title, 'status': target.get_status_display(),
                'url': '/market/%s/' % target.pk, 'extra': '¥%s' % target.price}
    if isinstance(target, ProductReview):
        return {'title': '评价：%s' % (target.content or '无内容'),
                'status': target.get_status_display() if hasattr(target, 'get_status_display') else '',
                'url': '/orders/%s/' % target.order.order_no, 'extra': '%s 星' % target.score}
    if target is not None and hasattr(target, 'display_name'):
        return {'title': target.display_name, 'status': target.get_status_display(),
                'url': '/users/%s/' % target.pk, 'extra': target.campus}
    return {'title': '对象已删除', 'status': '', 'url': '', 'extra': ''}


def create_report(reporter, data, images, request=None):
    """同一用户 24 小时内不能重复举报同一对象（REQ-035）。"""
    target = get_target(data['target_type'], data['target_id'])
    if target is None:
        raise ValidationError('举报对象不存在或已删除')
    if str(reporter.pk) == str(data['target_id']) and data['target_type'] == 'user':
        raise ValidationError('不能举报自己')
    since = timezone.now() - timedelta(hours=24)
    if Report.objects.filter(reporter=reporter, target_type=data['target_type'],
                             target_id=str(data['target_id']), created_at__gte=since).exists():
        raise ValidationError('你已在 24 小时内举报过该对象，请耐心等待处理')
    with transaction.atomic():
        report = Report.objects.create(
            reporter=reporter, target_type=data['target_type'],
            target_id=str(data['target_id']), reason_type=data['reason_type'],
            description=(data.get('description') or '')[:400],
        )
        for upload in images or []:
            report.images.create(image=upload)
        log_operation(reporter, '提交举报', 'report', report.pk,
                      {}, {'target': '%s:%s' % (report.target_type, report.target_id)}, request)
        from accounts.models import User
        auditors = User.objects.filter(is_superuser=True) | User.objects.filter(
            groups__name__in=['auditor', 'admin'])
        for auditor in auditors.distinct():
            notify(auditor, '收到新的举报',
                   '有用户举报了%s，请及时处理' % report.get_target_type_display(),
                   '/moderation/reports/%s/' % report.pk, verb='report', actor=reporter)
    return report


def handle_report(report, handler, action, remark='', request=None, ban_days=30):
    if action not in VALID_ACTIONS:
        raise ValidationError('未知的处置动作')
    with transaction.atomic():
        report = Report.objects.select_for_update().get(pk=report.pk)
        if report.status in ('resolved', 'dismissed'):
            raise ValidationError('该举报已处理')
        target = get_target(report.target_type, report.target_id)
        owner = get_target_owner(target)
        before = {'report_status': report.status}

        if action == 'escalate':
            report.status = 'processing'
            report.result_action = 'escalate'
            report.result_remark = (remark or '已移交管理员处理')[:200]
            report.handler = handler
            report.save(update_fields=['status', 'result_action', 'result_remark', 'handler'])
            log_operation(handler, '举报移交管理员', 'report', report.pk, before,
                          {'status': 'processing'}, request)
            return report

        if action == 'dismiss':
            report.status = 'dismissed'
            report.result_remark = (remark or '举报不成立')[:200]
            if owner:
                notify(owner, '举报处理结果', '关于你发布内容的举报经核实不成立，内容保持正常展示',
                       '/', verb='report', actor=handler)
        elif action == 'takedown':
            if isinstance(target, LostFoundItem) and target.status != 'banned':
                target.status = 'banned'
                target.banned_reason = (remark or '违反平台规范')[:200]
                target.save(update_fields=['status', 'banned_reason', 'updated_at'])
            elif isinstance(target, Product) and target.status != 'banned':
                target.status = 'banned'
                target.banned_reason = (remark or '违反平台规范')[:200]
                target.save(update_fields=['status', 'banned_reason', 'updated_at'])
            elif isinstance(target, ProductReview):
                target.delete()
            report.status = 'resolved'
            report.result_remark = (remark or '内容违规，已下架')[:200]
            if owner:
                notify(owner, '内容已被下架',
                       '你发布的内容因违规被下架：%s，7 天内可提交申诉' % (remark or '违反平台规范'),
                       '/reports/%s/appeal/' % report.pk,
                       verb='report', actor=handler)
        elif action == 'warn':
            if owner:
                adjust_credit(owner, -5, '违规警告：%s' % (remark or '违反平台规范'), handler, request)
                notify(owner, '收到违规警告',
                       '你的内容被判定违规，已扣除 5 点信用分：%s' % (remark or '违反平台规范'),
                       '/accounts/security/', verb='report', actor=handler)
            report.status = 'resolved'
            report.result_remark = (remark or '警告并扣 5 分')[:200]
        elif action == 'ban':
            if owner is None:
                raise ValidationError('举报对象没有可封禁的用户')
            ban_user(owner, handler, ban_days, remark or '多次违规', report.pk, request)
            report.status = 'resolved'
            report.result_remark = (remark or '封禁用户 %s 天' % ban_days)[:200]

        report.result_action = action
        report.handler = handler
        report.handled_at = timezone.now()
        report.save(update_fields=['status', 'result_action', 'result_remark',
                                   'handler', 'handled_at'])
        log_operation(handler, '处理举报：%s' % report.get_result_action_display(),
                      'report', report.pk, before,
                      {'status': report.status, 'action': action, 'remark': remark}, request)
        notify(report.reporter, '举报处理结果',
               '你举报的内容已处理：%s' % report.get_result_action_display(),
               '/moderation/reports/%s/' % report.pk if handler.is_auditor else '/',
               verb='report', actor=handler)
    return report


def create_appeal(report, user, content, request=None):
    """违规下架后 7 天内可提交 1 次申诉（REQ-037）。"""
    target = get_target(report.target_type, report.target_id)
    owner = get_target_owner(target)
    if owner is None or owner.pk != user.pk:
        raise ValidationError('只有被处置内容的发布者可以申诉')
    if report.status != 'resolved' or report.result_action not in ('takedown', 'warn'):
        raise ValidationError('该举报结果不支持申诉')
    if report.handled_at and timezone.now() - report.handled_at > timedelta(days=7):
        raise ValidationError('已超过 7 天申诉有效期')
    if Appeal.objects.filter(report=report, user=user).exists():
        raise ValidationError('该举报你已提交过申诉，不能重复提交')
    appeal = Appeal.objects.create(report=report, user=user, content=content[:500])
    log_operation(user, '提交申诉', 'appeal', appeal.pk, {}, {'report': report.pk}, request)
    from accounts.models import User
    for auditor in User.objects.filter(is_superuser=True).distinct():
        notify(auditor, '收到新的申诉', '%s 对举报 #%s 的处置提出申诉'
               % (user.display_name, report.pk), '/moderation/appeals/', verb='appeal', actor=user)
    return appeal


def review_appeal(appeal, handler, approved, result='', request=None):
    with transaction.atomic():
        appeal = Appeal.objects.select_for_update().select_related('report', 'user').get(pk=appeal.pk)
        if appeal.status != 'pending':
            raise ValidationError('该申诉已处理')
        appeal.status = 'approved' if approved else 'rejected'
        appeal.handler = handler
        appeal.handled_at = timezone.now()
        appeal.result = (result or ('申诉通过，内容恢复展示' if approved else '申诉驳回'))[:200]
        appeal.save(update_fields=['status', 'handler', 'handled_at', 'result'])
        if approved:
            report = appeal.report
            target = get_target(report.target_type, report.target_id)
            if isinstance(target, LostFoundItem):
                target.status = 'active'
                target.banned_reason = ''
                target.save(update_fields=['status', 'banned_reason', 'updated_at'])
            elif isinstance(target, Product):
                target.status = 'active'
                target.banned_reason = ''
                target.save(update_fields=['status', 'banned_reason', 'updated_at'])
        log_operation(handler, '处理申诉', 'appeal', appeal.pk, {'status': 'pending'},
                      {'status': appeal.status, 'result': appeal.result}, request)
        notify(appeal.user, '申诉%s' % ('通过' if approved else '被驳回'), appeal.result,
               '/', verb='appeal', actor=handler)
    return appeal


def review_content(content_type, pk, reviewer, approved, reason='', request=None):
    """内容审核队列的统一入口：kind=item/product。"""
    if content_type == 'item':
        target = LostFoundItem.objects.filter(pk=pk).first()
        if target is None:
            raise ValidationError('内容不存在')
        return review_item(target, reviewer, approved, reason, request)
    if content_type == 'product':
        target = Product.objects.filter(pk=pk).first()
        if target is None:
            raise ValidationError('内容不存在')
        return review_product(target, reviewer, approved, reason, request)
    raise ValidationError('未知的内容类型')


def moderation_stats():
    today = timezone.now().date()
    return {
        'pending_reports': Report.objects.filter(status='pending').count(),
        'pending_items': LostFoundItem.objects.filter(status='pending').count(),
        'pending_products': Product.objects.filter(status='pending').count(),
        'processed_today': Report.objects.filter(handled_at__date=today).count(),
        'pending_appeals': Appeal.objects.filter(status='pending').count(),
        'today_logs': OperationLog.objects.filter(created_at__date=today).count(),
    }
