"""自定义表单控件：支持多文件上传的 FileInput（Django 4.2 内置控件禁止 multiple）。"""
from django import forms


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True
