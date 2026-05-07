from pydantic import BaseModel, Field
from typing import Optional, Dict, Any


# Judger schemas
class LLMBackend(BaseModel):
    model: str
    params: Dict[str, Any] = Field(default_factory=dict)


class JudgerBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    llm_backend: LLMBackend
    prompt_template: str = Field(..., min_length=1)


class JudgerCreate(JudgerBase):
    meta: Optional[Dict[str, Any]] = None


class JudgerUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    llm_backend: Optional[LLMBackend] = None
    prompt_template: Optional[str] = Field(None, min_length=1)
    meta: Optional[Dict[str, Any]] = None


class JudgerResponse(JudgerBase):
    judger_id: str
    meta: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True
