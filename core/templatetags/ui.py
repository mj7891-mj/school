"""模板过滤器：关键词高亮、查询串保留、状态徽标样式。"""
import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def highlight(text, keyword):
    text = escape(text or '')
    keyword = (keyword or '').strip()
    if not keyword:
        return mark_safe(text)
    pattern = re.compile(re.escape(escape(keyword)), re.IGNORECASE)
    return mark_safe(pattern.sub(lambda m: '<mark>%s</mark>' % m.group(0), text))


@register.simple_tag(takes_context=True)
def qs(context, **kwargs):
    """在保留全部 GET 条件的前提下替换指定参数。"""
    request = context.get('request')
    if request is None:
        return ''
    params = request.GET.copy()
    for key, value in kwargs.items():
        if value is None:
            params.pop(key, None)
        else:
            params[key] = value
    return params.urlencode()


@register.filter
def pill_class(status):
    mapping = {
        'pending': 'pending', 'active': 'active', 'open': 'active',
        'claiming': 'claiming', 'handover': 'handover', 'returned': 'completed',
        'reserved': 'pending', 'awaiting_trade': 'awaiting', 'trading': 'trading',
        'completed': 'completed', 'cancelled': 'cancelled', 'closed': 'closed',
        'rejected': 'rejected', 'expired': 'expired', 'offline': 'offline',
        'banned': 'banned', 'approved': 'completed', 'withdrawn': 'closed',
        'processing': 'processing', 'resolved': 'completed', 'dismissed': 'rejected',
        'normal': 'active', 'muted': 'pending',
    }
    return mapping.get(status, 'neutral')


@register.filter
def dict_get(mapping, key):
    if isinstance(mapping, dict):
        return mapping.get(key, '')
    return ''


@register.filter
def field_class(field, css):
    return field.as_widget(attrs={'class': css})
