"""表单定义：把校验规则写在表单层，视图只管业务流程"""
from django import forms

from .constants import META


class LoginForm(forms.Form):
    username = forms.CharField(label='用户名', max_length=16,
                               widget=forms.TextInput(attrs={'placeholder': '请输入用户名'}))
    password = forms.CharField(label='密码', max_length=32,
                               widget=forms.PasswordInput(attrs={'placeholder': '请输入密码'}))


class RegisterForm(forms.Form):
    username = forms.CharField(label='用户名', min_length=2, max_length=16,
                               widget=forms.TextInput(attrs={'placeholder': '2-16 个字符'}))
    password = forms.CharField(label='密码', min_length=6, max_length=32,
                               widget=forms.PasswordInput(attrs={'placeholder': '至少 6 位'}))
    campus = forms.ChoiceField(label='所在校区',
                               choices=[(c, c) for c in META['campuses']])


class ItemForm(forms.Form):
    """发布失物 / 招领信息"""
    type = forms.ChoiceField(label='信息类型', choices=[('lost', '寻物启事'), ('found', '招领启事')])
    title = forms.CharField(label='标题', max_length=60,
                            widget=forms.TextInput(attrs={'placeholder': '例如：图书馆三楼捡到一张校园卡'}))
    category = forms.ChoiceField(label='物品分类', choices=[(c, c) for c in META['lostCategories']])
    campus = forms.ChoiceField(label='校区', choices=[(c, c) for c in META['campuses']])
    place = forms.CharField(label='地点', max_length=60,
                            widget=forms.TextInput(attrs={'placeholder': '例如：图书馆三楼自习区'}))
    event_time = forms.CharField(label='发生时间', required=False, max_length=20,
                                 widget=forms.TextInput(attrs={'placeholder': '2026-12-13 14:20'}))
    description = forms.CharField(label='详细描述', max_length=600,
                                  widget=forms.Textarea(attrs={'placeholder': '颜色、特征、内含物品等，越具体越容易对上'}))
    contact = forms.CharField(label='联系方式', required=False, max_length=60,
                              widget=forms.TextInput(attrs={'placeholder': '手机号 / 微信 / QQ'}))
    reward = forms.CharField(label='酬谢（选填）', required=False, max_length=20,
                             widget=forms.TextInput(attrs={'placeholder': '例如：面议 / 50 元'}))
    image = forms.FileField(label='图片（选填）', required=False)


class GoodsForm(forms.Form):
    """上架二手商品"""
    title = forms.CharField(label='商品名称', max_length=60,
                            widget=forms.TextInput(attrs={'placeholder': '例如：二手考研数学全套资料'}))
    category = forms.ChoiceField(label='分类', choices=[(c, c) for c in META['goodsCategories']])
    campus = forms.ChoiceField(label='校区', choices=[(c, c) for c in META['campuses']])
    price = forms.FloatField(label='价格（元）', min_value=0.01, max_value=100000)
    condition = forms.ChoiceField(label='成色', choices=[(c, c) for c in META['conditions']])
    description = forms.CharField(label='商品描述', max_length=600,
                                  widget=forms.Textarea(attrs={'placeholder': '入手时间、使用情况、配件是否齐全'}))
    image = forms.FileField(label='图片（选填）', required=False)


class ClaimForm(forms.Form):
    """认领申请"""
    message = forms.CharField(label='认领说明', min_length=5, max_length=400,
                              widget=forms.Textarea(attrs={
                                  'placeholder': '说说物品特征、丢失时间地点，便于发布者核对',
                                  'rows': 3}))


class ReportForm(forms.Form):
    """举报"""
    reason = forms.ChoiceField(label='举报原因',
                               choices=[(r, r) for r in META['reportReasons']])
    detail = forms.CharField(label='补充说明', min_length=5, max_length=400,
                             widget=forms.Textarea(attrs={'rows': 3,
                                                          'placeholder': '请说明具体问题'}))


class OrderForm(forms.Form):
    """下单备注"""
    note = forms.CharField(label='交易备注', required=False, max_length=60,
                           widget=forms.TextInput(attrs={'placeholder': '例如：今晚七点宿舍楼下'}))
