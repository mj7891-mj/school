#!/usr/bin/env python
"""校园失物招领与二手交易平台 —— Django 版管理入口"""
import os
import sys


def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'shiguang.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "无法导入 Django，请确认已安装：pip install django==4.2.30"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
