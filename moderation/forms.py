"""治理后台表单：举报、处置、申诉、敏感词。"""
from django import forms

from core.widgets import MultipleFileInput
from moderation.models import Appeal, Report, SensitiveWord


class ReportForm(forms.Form):
    target_type = forms.ChoiceField(label='举报对象', choices=Report.TARGET_CHOICES)
    target_id = forms.CharField(label='对象编号', max_length=40,
                                widget=forms.HiddenInput())
    reason_type = forms.ChoiceField(label='举报原因', choices=Report.REASON_CHOICES)
    description = forms.CharField(label='补充说明', required=False, max_length=400,
                                  widget=forms.Textarea(attrs={'rows': 3,
                                                               'placeholder': '请描述违规情况，便于审核员核实'}))
    images = forms.FileField(label='凭证图片', required=False,
                             widget=MultipleFileInput(attrs={'multiple': True}),
                             help_text='最多 3 张，支持 jpg/png/webp')


class HandleReportForm(forms.Form):
    action = forms.ChoiceField(label='处置动作', choices=Report.ACTION_CHOICES)
    remark = forms.CharField(label='处理说明', required=False, max_length=200,
                             widget=forms.Textarea(attrs={'rows': 2}))
    ban_days = forms.IntegerField(label='封禁天数', required=False, min_value=1, max_value=3650,
                                  initial=30)


class AppealForm(forms.ModelForm):
    class Meta:
        model = Appeal
        fields = ['content']
        widgets = {
            'content': forms.Textarea(attrs={'rows': 4,
                                             'placeholder': '请说明申诉理由，并补充可核实的证据信息'}),
        }


class SensitiveWordForm(forms.ModelForm):
    class Meta:
        model = SensitiveWord
        fields = ['word', 'level', 'is_active']
