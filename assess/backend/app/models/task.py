from sqlalchemy import Column, String, Text, JSON, Index
from sqlalchemy.dialects.mysql import CHAR
from app.core.database import Base


class Task(Base):
    """Task model - Evaluation task definitions"""

    __tablename__ = "tasks"

    task_id = Column(CHAR(36), primary_key=True)
    name = Column(String(255), nullable=False, index=True)
    desc = Column(Text, nullable=True)
    ctx_ids = Column(JSON, nullable=False, default=list)
    judger_ids = Column(JSON, nullable=False, default=list)
    default_judger_id = Column(CHAR(36), nullable=True, index=True)
    judge_output_spec = Column(JSON, nullable=False)
    meta = Column(JSON, nullable=False)
    tags = Column(JSON, nullable=False, default=list)

    __table_args__ = (
        Index('idx_task_name', 'name'),
        Index('idx_default_judger', 'default_judger_id'),
    )
