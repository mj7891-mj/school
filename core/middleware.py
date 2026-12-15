"""请求级中间件：request_id 透传，便于结构化日志与排障。"""
import threading
import uuid

_thread_locals = threading.local()


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.headers.get('X-Request-ID') or uuid.uuid4().hex[:12]
        request.request_id = request_id
        _thread_locals.request_id = request_id
        response = self.get_response(request)
        response['X-Request-ID'] = request_id
        return response
