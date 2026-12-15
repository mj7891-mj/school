"""失物招领对象级权限。"""
from accounts.permissions import is_admin, is_auditor


def can_edit_item(user, item):
    return bool(user.is_authenticated and (user.pk == item.publisher_id or is_admin(user)))


def can_view_item(user, item):
    if item.status in ('active', 'claiming', 'handover', 'returned', 'closed', 'expired'):
        return True
    if not user.is_authenticated:
        return False
    return user.pk == item.publisher_id or is_auditor(user)


def can_view_contact(user, item):
    if not user.is_authenticated:
        return False
    if user.pk == item.publisher_id or is_auditor(user):
        return True
    if item.contact_visibility == 'public':
        return True
    return item.claims.filter(applicant=user, status__in=['approved', 'completed']).exists()


def can_claim(user, item):
    if not user.is_authenticated:
        return False
    if not user.is_student_verified or user.status != 'normal' or user.credit_score < 60:
        return False
    if item.publisher_id == user.pk or item.status != 'active':
        return False
    return not item.claims.filter(
        applicant=user, status__in=['pending', 'approved', 'completed']
    ).exists()


def can_review_claim(user, claim):
    return bool(user.is_authenticated and (
        claim.item.publisher_id == user.pk or is_auditor(user)
    ))


def can_handover(user, claim):
    return bool(user.is_authenticated and (
        claim.applicant_id == user.pk or claim.item.publisher_id == user.pk
    ))
