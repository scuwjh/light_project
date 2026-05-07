from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any


# Common schemas
class JudgeOutputSpec(BaseModel):
    """Judge output specification"""
    schema_version: str = "v1"
    json_schema: Optional[Dict[str, Any]] = None
    grade_field_path: str = "$.grade"
    grade_type: str = "int"  # int | string
    grade_scale: Optional[str] = None  # "1-5" | "pass-fail" | custom
    notes: Optional[str] = None


# Task schemas
class TaskBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    desc: Optional[str] = None
    ctx_ids: List[str] = Field(default_factory=list)
    judger_ids: List[str] = Field(default_factory=list)
    default_judger_id: Optional[str] = None
    judge_output_spec: JudgeOutputSpec
    tags: List[str] = Field(default_factory=list)


class TaskCreate(TaskBase):
    pass


class TaskUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    desc: Optional[str] = None
    ctx_ids: Optional[List[str]] = None
    judger_ids: Optional[List[str]] = None
    default_judger_id: Optional[str] = None
    judge_output_spec: Optional[JudgeOutputSpec] = None
    tags: Optional[List[str]] = None


class TaskResponse(TaskBase):
    task_id: str
    meta: Dict[str, Any]

    class Config:
        from_attributes = True
