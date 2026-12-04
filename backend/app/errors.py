"""领域规则校验失败：路由层统一转换为 {ok: false, message} 业务回执。"""
from __future__ import annotations


class DomainError(Exception):
    """业务规则不满足时抛出；HTTP 状态保持 200，由响应体 ok=false 表达失败。"""

    def __init__(self, message: str, *, status_code: int = 200) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
