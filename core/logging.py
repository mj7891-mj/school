"""日志过滤器：把当前请求的 request_id 注入日志记录。"""
import logging

from core.middleware import _thread_locals


class RequestIDFilter(logging.Filter):
    def filter(self, record):
        record.request_id = getattr(_thread_locals, 'request_id', '-')
        return True
