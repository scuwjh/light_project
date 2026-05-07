"""Request ID 中间件"""
from contextvars import ContextVar

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from utils.snowflake import generator

id_gen = generator(1, 1)
request_id_ctx_var: ContextVar[str] = ContextVar("request_id", default=f"{next(id_gen):x}")


def get_request_id() -> str:
    """获取当前请求 ID"""
    return request_id_ctx_var.get()


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Request ID 中间件"""

    async def dispatch(self, request: Request, call_next):
        # 从请求头获取或生成新的 request_id
        request_id = request.headers.get("x-request-id", f"{next(id_gen):x}")
        token = request_id_ctx_var.set(request_id)

        try:
            response = await call_next(request)
            return response
        finally:
            request_id_ctx_var.reset(token)
