from pydantic import BaseModel
from typing import List, Optional, Any, Dict
from app.utils.advanced_filter import MatchOperator, LogicOperator


class FilterConditionRequest(BaseModel):
    """Single filter condition请求"""
    field: str
    operator: MatchOperator
    value: Optional[Any] = None


class AdvancedFilterRequest(BaseModel):
    """Advanced filter request"""
    conditions: List[FilterConditionRequest]
    logic: LogicOperator = LogicOperator.AND
    page: int = 1
    page_size: int = 50
    sort_by: str = "id"
    sort_order: str = "desc"
    upload_filename: Optional[str] = None
    preset_id: Optional[str] = None  # Preset ID, if provided load filter conditions from preset


class GroupConfigRequest(BaseModel):
    """Group configuration请求"""
    field: str
    order: str = "asc"  # 'asc' or 'desc'


class MultiLevelGroupRequest(BaseModel):
    """Multi-level grouping请求"""
    group_configs: List[GroupConfigRequest]
    filters: Optional[AdvancedFilterRequest] = None
    page: int = 1
    page_size: int = 50
    upload_filename: Optional[str] = None


class FieldStatistics(BaseModel):
    """Field statistics"""
    unique_count: int
    max_length: int
    non_empty_rate: float
    has_empty: bool
    use_input: bool
    unique_values: List[str]


class FieldStatisticsResponse(BaseModel):
    """Field statistics响应"""
    statistics: Dict[str, FieldStatistics]
