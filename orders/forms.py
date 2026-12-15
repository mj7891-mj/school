"""订单表单：下单信息与评价在 market.forms 中。"""
from django import forms

from orders.models import Order


class OrderCreateForm(forms.Form):
    trade_method = forms.ChoiceField(label='交易方式', choices=Order.TRADE_METHOD_CHOICES)
    trade_location = forms.CharField(label='交易地点', max_length=80,
                                     widget=forms.TextInput(attrs={'placeholder': '例如：图书馆一楼大厅'}))
    trade_time = forms.CharField(label='期望交易时间', max_length=60,
                                 widget=forms.TextInput(attrs={'placeholder': '例如：本周三下午 3 点'}))
    remark = forms.CharField(label='备注（选填）', required=False, max_length=200,
                             widget=forms.Textarea(attrs={'rows': 2,
                                                          'placeholder': '可说明见面方式或特殊需求'}))


class OrderCancelForm(forms.Form):
    reason = forms.CharField(label='取消原因', max_length=200,
                             widget=forms.Textarea(attrs={'rows': 2}))
