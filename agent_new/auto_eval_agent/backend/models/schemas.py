"""Pydantic schemas for API data models."""

from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import datetime
from enum import Enum


class RuleType(str, Enum):
    """Rule type enum."""
    VIOLATION = "VIOLATION"
    QUALITY = "QUALITY"
    HYBRID = "HYBRID"


class RuleInfo(BaseModel):
    """Rule information model."""
    id: str
    name: str
    type: RuleType
    description: str


class FileStatus(str, Enum):
    """File status enum."""
    READY = "ready"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class FileInfo(BaseModel):
    """File information model."""
    id: str
    filename: str
    filepath: str
    uploaded_at: datetime
    size: int
    status: FileStatus


class EvaluationRequest(BaseModel):
    """Evaluation request model."""
    file_id: str
    rule_ids: list[str]  # 支持多个规则
    evaluation_count: int = 3


class EvaluationResponse(BaseModel):
    """Evaluation response model."""
    task_id: str
    message: str


class TaskStatus(str, Enum):
    """Task status enum."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EvaluationStatus(BaseModel):
    """Evaluation status model."""
    task_id: str
    status: TaskStatus
    progress: int
    message: str
    result_file: Optional[str] = None
    report_file: Optional[str] = None


class UploadResponse(BaseModel):
    """File upload response model."""
    success: bool
    file: Optional[FileInfo] = None
    message: str
