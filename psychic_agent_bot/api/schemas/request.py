"""请求数据模型"""
from pydantic import BaseModel


class MessageIn(BaseModel):
    """消息输入模型"""

    from_user: bool
    text: str
    ts_ms: int = 0
    is_easy: bool = False


class AdvisorRequest(BaseModel):
    """完整顾问回复请求"""

    log_id: str | None = None
    star_name: str = "Advisor"
    product: str = "genescope"
    order_duration_ts_ms: int = 0
    last_rush_ts_ms: int = 0
    summary: str = ""
    history: list[MessageIn] = []
    channel: str = "unknown"
    order_id: str | None = None


class RouterRequest(BaseModel):
    """路由判断请求"""

    log_id: str | None = None
    star_name: str = "Advisor"
    product: str = "genescope"
    order_duration_ts_ms: int = 0
    last_rush_ts_ms: int = 0
    summary: str = ""
    history: list[MessageIn] = []
    channel: str = "unknown"
