from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List


# Response schemas
class Producer(BaseModel):
    model: str
    model_version: Optional[str] = None
    prompt_version: Optional[str] = None
    decoding: Optional[Dict[str, Any]] = None


class ResponseBase(BaseModel):
    ctx_id: str
    content: str
    producer: Producer


class ResponseCreate(ResponseBase):
    pass


class ResponseUpdate(BaseModel):
    content: Optional[str] = None
    producer: Optional[Producer] = None


class ResponseResponse(ResponseBase):
    resp_id: str
    meta: Dict[str, Any]

    class Config:
        from_attributes = True


# Judge request schemas
class JudgerConfig(BaseModel):
    """Configuration for a single judger"""
    judger_id: str
    temperature: float = Field(default=0.7, ge=0.0, le=1.0)
    prompt_template_id: Optional[str] = None
    prompt_content: Optional[str] = None


class JudgeRequest(BaseModel):
    """Request to judge a response with configured judgers"""
    resp_id: str
    ctx_id: str
    judger_configs: List[JudgerConfig]
