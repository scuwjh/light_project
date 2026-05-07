from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List


# Evaluation schemas
class RawJudge(BaseModel):
    output: str
    think: Optional[str] = None


class GradeParse(BaseModel):
    method: str  # json_schema | regex | custom
    schema_version: str = "v1"
    extract_path: str = "$.grade"
    raw_parsed: Optional[Dict[str, Any]] = None


class HumanReview(BaseModel):
    grade: int
    note: Optional[str] = None
    reviewed_at: Optional[int] = None
    reviewer: Optional[str] = None


class EvaluationBase(BaseModel):
    ctx_id: str
    resp_id: str
    judger_id: Optional[str] = None
    raw_judge: Optional[RawJudge] = None
    grade_parse: Optional[GradeParse] = None
    grade: Optional[int] = None
    human_review: Optional[HumanReview] = None


class EvaluationCreate(BaseModel):
    ctx_id: str
    resp_id: str
    judger_id: Optional[str] = None
    raw_judge: Optional[RawJudge] = None
    grade_parse: Optional[GradeParse] = None
    grade: Optional[int] = None
    human_review: Optional[HumanReview] = None


class EvaluationUpdate(BaseModel):
    raw_judge: Optional[RawJudge] = None
    grade_parse: Optional[GradeParse] = None
    grade: Optional[int] = None
    human_review: Optional[HumanReview] = None


class EvaluationResponse(EvaluationBase):
    eval_id: str
    meta: Dict[str, Any]

    class Config:
        from_attributes = True


# Annotation schemas (Feature 1)
class AnnotationCreate(BaseModel):
    ctx_id: str
    resp_id: str
    human_review: HumanReview


class AnnotationUpdate(BaseModel):
    human_review: HumanReview


class AnnotationListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[Dict[str, Any]]


# Review schemas (Feature 2)
class ReviewUpdate(BaseModel):
    human_review: HumanReview


class ReviewListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[Dict[str, Any]]


# Evaluate schemas (Feature 3)
class FewshotFilter(BaseModel):
    only_reviewed: bool = True
    human_grades: Optional[List[int]] = None
    recent_days: Optional[int] = None


class EvaluateRequest(BaseModel):
    task_id: str
    ctx_id: str
    resp_id: str
    judger_id: Optional[str] = None
    fewshot_k: int = Field(default=8, ge=0, le=20)
    fewshot_filter: Optional[FewshotFilter] = None


class EvaluateResponse(BaseModel):
    eval_id: str
    grade: Optional[int]
    raw_judge: RawJudge
    grade_parse: GradeParse
    fewshots_used: int
