from pydantic import BaseModel
from typing import List, Optional, Any
from datetime import datetime


class FilterPresetBase(BaseModel):
    """筛选条件预设基础模型"""
    name: str
    description: Optional[str] = None
    conditions: List[dict]
    logic: str


class FilterPresetCreate(FilterPresetBase):
    """创建筛选条件预设请求"""
    pass


class FilterPresetResponse(FilterPresetBase):
    """筛选条件预设响应"""
    id: str
    created_at: str
    last_used: Optional[str] = None
    use_count: int = 0

    class Config:
        from_attributes = True


class FilterPresetList(BaseModel):
    """筛选条件预设列表响应"""
    presets: List[FilterPresetResponse]
    total: int
