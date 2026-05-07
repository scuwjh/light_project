from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Dict, Any
from datetime import datetime


class OrderRecordBase(BaseModel):
    order_id: str
    is_badcase: bool = False
    问题定位: Optional[str] = None
    model_id: Optional[str] = None
    问题类型: Optional[List[str]] = []
    stage: Optional[str] = None
    备注: Optional[str] = None
    product: Optional[str] = None
    msg_idx: Optional[int] = None
    anno_by: Optional[str] = None
    is_es_order: bool = False
    order_date: Optional[str] = None
    anno_date: Optional[str] = None
    ab_test_baseline: Optional[str] = None
    ab_test_es_reply: Optional[str] = None
    ab_test_reward: Optional[str] = None
    候选集链接: Optional[Dict[str, str]] = None
    LS链接: Optional[Dict[str, str]] = None
    upload_filename: Optional[str] = None


class OrderRecordCreate(OrderRecordBase):
    pass


class OrderRecordResponse(OrderRecordBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class OrderRecordQuery(BaseModel):
    """Query parameters for filtering and sorting"""
    page: int = 1
    page_size: int = 50

    # Filters
    is_badcase: Optional[bool] = None
    问题定位: Optional[str] = None
    model_id: Optional[str] = None
    问题类型: Optional[str] = None
    stage: Optional[str] = None
    product: Optional[str] = None
    anno_by: Optional[str] = None
    is_es_order: Optional[bool] = None
    order_date: Optional[str] = None
    anno_date: Optional[str] = None
    ab_test_baseline: Optional[str] = None
    upload_filename: Optional[str] = None

    # Sorting
    sort_by: Optional[str] = "id"
    sort_order: Optional[str] = "desc"  # asc or desc

    # Search
    search: Optional[str] = None


class PaginatedResponse(BaseModel):
    """Paginated response model"""
    total: int
    page: int
    page_size: int
    data: List[OrderRecordResponse]


class StatisticsResponse(BaseModel):
    """Statistics response model"""
    total_records: int
    badcase_count: int
    badcase_rate: float
    total_orders: int
    order_level_badcase_count: int
    order_level_badcase_rate: float
    context_badcase_count: int
    context_badcase_rate: float
    问题定位_distribution: Dict[str, int]
    问题类型_distribution: Dict[str, int]
    stage_distribution: Dict[str, int]
    model_id_distribution: Dict[str, int]
    product_distribution: Dict[str, int]
    anno_by_distribution: Dict[str, int]
    date_distribution: Dict[str, int]


class UploadResponse(BaseModel):
    """Upload response model"""
    filename: str
    records_count: int
    message: str
