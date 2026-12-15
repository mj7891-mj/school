"""失物招领表单。"""
from django import forms
from django.utils import timezone

from core.models import Campus, Category
from core.widgets import MultipleFileInput
from lostfound.models import LostFoundItem


class ItemForm(forms.Form):
    type = forms.ChoiceField(label='信息类型', choices=LostFoundItem.TYPE_CHOICES)
    title = forms.CharField(label='标题', max_length=60,
                            widget=forms.TextInput(attrs={'placeholder': '例如：图书馆三楼捡到一张校园卡'}))
    category = forms.ModelChoiceField(label='物品分类', queryset=Category.objects.none())
    campus = forms.ChoiceField(label='校区', choices=[])
    location = forms.CharField(label='丢失 / 拾获地点', max_length=80,
                               widget=forms.TextInput(attrs={'placeholder': '例如：图书馆三楼自习区'}))
    happened_at = forms.DateTimeField(
        label='丢失 / 拾获时间', input_formats=['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M', '%Y-%m-%d'],
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
    )
    storage_place = forms.CharField(label='物品暂存点（拾获填写）', required=False, max_length=80,
                                    widget=forms.TextInput(attrs={'placeholder': '例如：宿管阿姨值班室'}))
    description = forms.CharField(label='详细描述', max_length=800,
                                  widget=forms.Textarea(attrs={'rows': 5,
                                                               'placeholder': '颜色、特征、内含物品等，越具体越容易对上'}))
    contact = forms.CharField(label='联系方式', required=False, max_length=60,
                              widget=forms.TextInput(attrs={'placeholder': '手机号 / 微信 / QQ'}))
    contact_visibility = forms.ChoiceField(label='联系方式可见性',
                                           choices=LostFoundItem.VISIBILITY_CHOICES)
    reward = forms.CharField(label='酬谢（选填）', required=False, max_length=30)
    images = forms.FileField(
        label='物品图片', required=False,
        widget=MultipleFileInput(attrs={'multiple': True}),
        help_text='1-6 张，支持 jpg/png/webp，单张不超过 5MB',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = Category.objects.filter(scope='lostfound', is_active=True)
        self.fields['campus'].choices = [('', '请选择校区')] + [
            (c.name, c.name) for c in Campus.objects.filter(is_active=True)
        ]
        self.fields['happened_at'].initial = timezone.now().strftime('%Y-%m-%dT%H:%M')


class ClaimForm(forms.Form):
    proof_text = forms.CharField(
        label='认领说明', min_length=20, max_length=500,
        widget=forms.Textarea(attrs={'rows': 4,
                                     'placeholder': '请描述物品特征、丢失时间地点等，至少 20 字，便于发布者核对'}),
    )
    evidences = forms.FileField(
        label='凭证图片', required=False,
        widget=MultipleFileInput(attrs={'multiple': True}),
        help_text='1-3 张，支持 jpg/png/webp',
    )


class HandoverForm(forms.Form):
    location = forms.CharField(label='交接地点', max_length=80,
                               widget=forms.TextInput(attrs={'placeholder': '例如：图书馆一楼服务台'}))


class ClaimReviewForm(forms.Form):
    action = forms.ChoiceField(label='处理动作', choices=[('approve', '同意认领'), ('reject', '驳回申请')])
    reason = forms.CharField(label='驳回理由 / 审批备注', required=False, max_length=200,
                             widget=forms.Textarea(attrs={'rows': 2}))
