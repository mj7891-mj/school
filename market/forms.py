"""二手市场表单：商品、订单、评价。"""
from django import forms

from core.models import Campus, Category
from core.widgets import MultipleFileInput
from market.models import Product

REVIEW_TAGS = ['描述相符', '沟通顺畅', '发货及时', '态度友好', '物超所值', '包装完好']


class ProductForm(forms.Form):
    title = forms.CharField(label='商品名称', max_length=60,
                            widget=forms.TextInput(attrs={'placeholder': '例如：二手考研数学全套资料'}))
    description = forms.CharField(label='商品描述', max_length=1000,
                                  widget=forms.Textarea(attrs={'rows': 5,
                                                               'placeholder': '入手时间、使用情况、配件是否齐全'}))
    price = forms.DecimalField(label='价格（元）', min_value=0.01, max_value=99999,
                               decimal_places=2, max_digits=8)
    original_price = forms.DecimalField(label='原价（选填）', required=False,
                                        min_value=0, max_value=99999,
                                        decimal_places=2, max_digits=8)
    condition = forms.ChoiceField(label='成色', choices=Product.CONDITION_CHOICES)
    category = forms.ModelChoiceField(label='分类', queryset=Category.objects.none())
    campus = forms.ChoiceField(label='校区', choices=[])
    trade_location = forms.CharField(label='交易地点', max_length=80,
                                     widget=forms.TextInput(attrs={'placeholder': '例如：三食堂门口'}))
    images = forms.FileField(
        label='商品图片', required=False,
        widget=MultipleFileInput(attrs={'multiple': True}),
        help_text='1-9 张，支持 jpg/png/webp，单张不超过 5MB',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = Category.objects.filter(scope='market', is_active=True)
        self.fields['campus'].choices = [('', '请选择校区')] + [
            (c.name, c.name) for c in Campus.objects.filter(is_active=True)
        ]

    def clean(self):
        data = super().clean()
        if data.get('original_price') and data.get('price') and \
                data['original_price'] < data['price']:
            self.add_error('original_price', '原价不能低于售价')
        return data


class ReviewForm(forms.Form):
    score = forms.ChoiceField(label='评分', choices=[(i, '%s 星' % i) for i in range(5, 0, -1)])
    tags = forms.MultipleChoiceField(
        label='标签', required=False,
        choices=[(tag, tag) for tag in REVIEW_TAGS],
        widget=forms.CheckboxSelectMultiple,
    )
    content = forms.CharField(label='评价内容', required=False, max_length=200,
                              widget=forms.Textarea(attrs={'rows': 3,
                                                           'placeholder': '说说这次交易的体验（200 字以内）'}))
    is_anonymous = forms.BooleanField(label='匿名评价', required=False)
