"""响应数据模型"""
from pydantic import BaseModel


class AdvisorResponse(BaseModel):
    """完整顾问回复响应"""

    log_id: str
    final_response: str
    selected_expert: str
    selected_skills: list[str] = []
    model_info: str = ""
    duration_ms: int
    check_passed: bool = True
    check_errors: list[str] = []


class RouterResponse(BaseModel):
    """路由判断响应"""

    log_id: str
    selected_expert: str
    force_expert: str = ""
    router_output: dict | None = None
    duration_ms: int


class HealthResponse(BaseModel):
    """健康检查响应"""

    status: str = "ok"
    version: str = "0.1.0"
