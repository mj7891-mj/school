"""账号相关表单：注册、登录、认证、资料、安全。"""
import re

from django import forms
from django.contrib.auth import authenticate
from django.db.models import Q

from accounts.models import User
from core.models import Campus


def campus_choices():
    return [('', '请选择校区')] + [(c.name, c.name) for c in Campus.objects.filter(is_active=True)]


def validate_password_strength(password):
    if len(password) < 8:
        raise forms.ValidationError('密码至少 8 位')
    if not re.search(r'[A-Za-z]', password) or not re.search(r'\d', password):
        raise forms.ValidationError('密码必须同时包含字母和数字')


class RegisterForm(forms.Form):
    username = forms.CharField(label='用户名', min_length=3, max_length=20,
                               widget=forms.TextInput(attrs={'placeholder': '3-20 位字母或数字'}))
    nickname = forms.CharField(label='昵称', max_length=20,
                               widget=forms.TextInput(attrs={'placeholder': '展示给其他同学的名字'}))
    student_no = forms.RegexField(label='学号', regex=r'^[A-Za-z0-9]{4,20}$',
                                  error_messages={'invalid': '学号应为 4-20 位字母或数字'},
                                  widget=forms.TextInput(attrs={'placeholder': '例如 20240001'}))
    campus = forms.ChoiceField(label='校区', choices=[])
    college = forms.CharField(label='院系（选填）', required=False, max_length=60)
    phone = forms.CharField(label='手机号（选填）', required=False, max_length=20)
    password1 = forms.CharField(label='密码', widget=forms.PasswordInput(attrs={'placeholder': '至少 8 位，含字母和数字'}))
    password2 = forms.CharField(label='确认密码', widget=forms.PasswordInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['campus'].choices = campus_choices()

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('该用户名已被注册')
        return username

    def clean_student_no(self):
        student_no = self.cleaned_data['student_no']
        if User.objects.filter(student_no=student_no).exists():
            raise forms.ValidationError('该学号已注册')
        return student_no

    def clean_password1(self):
        password = self.cleaned_data['password1']
        validate_password_strength(password)
        return password

    def clean(self):
        data = super().clean()
        if data.get('password1') and data.get('password2') and data['password1'] != data['password2']:
            self.add_error('password2', '两次输入的密码不一致')
        return data

    def save(self):
        data = self.cleaned_data
        user = User.objects.create_user(
            username=data['username'], password=data['password1'],
            nickname=data['nickname'], student_no=data['student_no'],
            campus=data['campus'], college=data.get('college', ''),
            phone=data.get('phone', ''),
        )
        return user


class LoginForm(forms.Form):
    username = forms.CharField(label='学号 / 用户名', max_length=40,
                               widget=forms.TextInput(attrs={'placeholder': '请输入学号或用户名',
                                                             'autocomplete': 'username'}))
    password = forms.CharField(label='密码', max_length=64,
                               widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}))

    def __init__(self, *args, **kwargs):
        self.request = kwargs.pop('request', None)
        super().__init__(*args, **kwargs)
        self.user = None

    def clean(self):
        data = super().clean()
        name = (data.get('username') or '').strip()
        password = data.get('password') or ''
        if not name or not password:
            return data
        target = User.objects.filter(Q(username__iexact=name) | Q(student_no=name)).first()
        if target:
            self.user = authenticate(self.request, username=target.username, password=password)
        if self.user is None:
            raise forms.ValidationError('用户名或密码不正确')
        return data


class VerificationForm(forms.Form):
    real_name = forms.CharField(label='真实姓名', max_length=30)
    student_no = forms.CharField(label='学号', max_length=20)
    evidence = forms.FileField(label='学生证照片', required=True,
                               help_text='支持 jpg/png/webp，不超过 5MB')

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user')
        super().__init__(*args, **kwargs)
        self.fields['student_no'].initial = self.user.student_no or ''

    def clean_student_no(self):
        student_no = self.cleaned_data['student_no']
        if student_no != (self.user.student_no or ''):
            raise forms.ValidationError('学号与注册信息不一致')
        return student_no


class ProfileForm(forms.Form):
    nickname = forms.CharField(label='昵称', max_length=20)
    campus = forms.ChoiceField(label='校区', choices=[])
    college = forms.CharField(label='院系', required=False, max_length=60)
    phone = forms.CharField(label='手机号', required=False, max_length=20,
                            help_text='仅交易/认领双方可见')
    avatar = forms.FileField(label='头像', required=False, help_text='jpg/png/webp，不超过 5MB')

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user')
        super().__init__(*args, **kwargs)
        self.fields['campus'].choices = campus_choices()
        self.fields['nickname'].initial = self.user.nickname
        self.fields['campus'].initial = self.user.campus
        self.fields['college'].initial = self.user.college
        self.fields['phone'].initial = self.user.phone


class PasswordChangeForm(forms.Form):
    old_password = forms.CharField(label='当前密码', widget=forms.PasswordInput())
    new_password1 = forms.CharField(label='新密码', widget=forms.PasswordInput())
    new_password2 = forms.CharField(label='确认新密码', widget=forms.PasswordInput())

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user')
        super().__init__(*args, **kwargs)

    def clean_old_password(self):
        password = self.cleaned_data['old_password']
        if not self.user.check_password(password):
            raise forms.ValidationError('当前密码不正确')
        return password

    def clean_new_password1(self):
        password = self.cleaned_data['new_password1']
        validate_password_strength(password)
        return password

    def clean(self):
        data = super().clean()
        if data.get('new_password1') and data.get('new_password2') and \
                data['new_password1'] != data['new_password2']:
            self.add_error('new_password2', '两次输入的新密码不一致')
        return data


class PasswordResetForm(forms.Form):
    student_no = forms.CharField(label='学号', max_length=20)
    phone = forms.CharField(label='注册手机号', max_length=20)
    new_password1 = forms.CharField(label='新密码', widget=forms.PasswordInput())
    new_password2 = forms.CharField(label='确认新密码', widget=forms.PasswordInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = None

    def clean_new_password1(self):
        password = self.cleaned_data['new_password1']
        validate_password_strength(password)
        return password

    def clean(self):
        data = super().clean()
        student_no = data.get('student_no')
        phone = data.get('phone')
        if student_no and phone:
            user = User.objects.filter(student_no=student_no, phone=phone).first()
            if not user:
                raise forms.ValidationError('学号与手机号不匹配，请到校务处重置')
            self.user = user
        if data.get('new_password1') and data.get('new_password2') and \
                data['new_password1'] != data['new_password2']:
            self.add_error('new_password2', '两次输入的新密码不一致')
        return data
