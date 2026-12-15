"""公共工具：审计日志、图片安全重编码、分页、敏感词检查。"""
import io
import os
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from PIL import Image, UnidentifiedImageError

from core.models import OperationLog


def get_client_ip(request):
    if not request:
        return ''
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        return forwarded.split(',')[0].strip()[:45]
    return (request.META.get('REMOTE_ADDR') or '')[:45]


def log_operation(actor, action, target_type='', target_id='', before=None, after=None, request=None):
    """所有敏感操作必须调用；同事务内由调用方保证。"""
    return OperationLog.objects.create(
        actor=actor if getattr(actor, 'is_authenticated', False) else None,
        action=action,
        target_type=target_type or '',
        target_id=str(target_id or ''),
        before=before or {},
        after=after or {},
        ip=get_client_ip(request),
        ua=(request.META.get('HTTP_USER_AGENT', '')[:255] if request else ''),
    )


def paginate(request, queryset, per_page=20):
    return Paginator(queryset, per_page).get_page(request.GET.get('page'))


ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}


def process_image(upload, max_mb=None):
    """校验图片类型/大小，并用 Pillow 重编码去除 EXIF；返回可保存的 ContentFile。"""
    max_mb = max_mb or getattr(settings, 'MAX_IMAGE_SIZE_MB', 5)
    if not upload:
        return None
    if upload.size > max_mb * 1024 * 1024:
        raise ValidationError('图片不能超过 %s MB' % max_mb)
    ext = Path(upload.name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError('仅支持 jpg / png / webp 图片')
    try:
        upload.seek(0)
        image = Image.open(upload)
        image.verify()
        upload.seek(0)
        image = Image.open(upload)
        image.load()
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError('文件不是有效图片')

    has_alpha = image.mode in ('RGBA', 'LA') or (
        image.mode == 'P' and 'transparency' in image.info
    )
    if has_alpha:
        image = image.convert('RGBA')
        output = io.BytesIO()
        image.save(output, format='PNG', optimize=True)
        filename = Path(upload.name).stem[:40] + '.png'
        content_type = 'image/png'
    else:
        image = image.convert('RGB')
        output = io.BytesIO()
        image.save(output, format='JPEG', quality=85, optimize=True)
        filename = Path(upload.name).stem[:40] + '.jpg'
        content_type = 'image/jpeg'
    output.seek(0)
    return ContentFile(output.read(), name=filename)


def check_sensitive(*texts):
    """返回 (level, word)：level=block 阻止提交，warn 转人工审核。"""
    from moderation.models import SensitiveWord

    blob = ' '.join([str(t or '') for t in texts]).lower()
    for row in SensitiveWord.objects.filter(is_active=True, level='block'):
        if row.word.lower() in blob:
            return 'block', row.word
    for row in SensitiveWord.objects.filter(is_active=True, level='warn'):
        if row.word.lower() in blob:
            return 'warn', row.word
    return None, None


def human_size(num):
    if not num:
        return '0 B'
    for unit in ('B', 'KB', 'MB', 'GB'):
        if num < 1024:
            return '%.0f %s' % (num, unit)
        num /= 1024.0
    return '%.1f TB' % num
