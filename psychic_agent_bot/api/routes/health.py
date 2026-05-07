"""健康检查路由"""
from fastapi import APIRouter

from api.schemas.response import HealthResponse

router = APIRouter()


@router.get("/healthy", response_model=str)
async def health_check():
    """健康检查"""
    return "I'm OK"


@router.get("/health", response_model=HealthResponse)
async def health_detail():
    """详细健康检查"""
    return HealthResponse(status="ok", version="0.1.0")
