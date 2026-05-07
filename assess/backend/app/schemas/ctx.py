from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any


# Context schemas
class MscMessage(BaseModel):
    from_user: bool
    text: str
    ts_ms: int


class ContextInput(BaseModel):
    msc_dict: List[MscMessage]
    strategy: Optional[str] = None
    order_datetime: Optional[str] = None


class CtxBase(BaseModel):
    msc_prompt: str
    input: ContextInput
    note: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class CtxCreate(CtxBase):
    pass


class CtxUpdate(BaseModel):
    msc_prompt: Optional[str] = None
    input: Optional[ContextInput] = None
    note: Optional[str] = None
    tags: Optional[List[str]] = None


class CtxResponse(CtxBase):
    ctx_id: str
    meta: Dict[str, Any]

    class Config:
        from_attributes = True
