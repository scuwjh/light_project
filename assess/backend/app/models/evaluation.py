from sqlalchemy import Column, String, Integer, JSON, Index
from sqlalchemy.dialects.mysql import CHAR
from app.core.database import Base


class Evaluation(Base):
    """Evaluation model - Evaluation records with machine grades and human reviews"""

    __tablename__ = "evaluations"

    eval_id = Column(CHAR(36), primary_key=True)
    ctx_id = Column(CHAR(36), nullable=False, index=True)
    resp_id = Column(CHAR(36), nullable=False, index=True)
    judger_id = Column(CHAR(36), nullable=True, index=True)
    raw_judge = Column(JSON, nullable=True)
    grade_parse = Column(JSON, nullable=True)
    grade = Column(Integer, nullable=True, index=True)
    human_review = Column(JSON, nullable=True)
    meta = Column(JSON, nullable=False)

    __table_args__ = (
        Index('idx_eval_ctx', 'ctx_id'),
        Index('idx_eval_resp', 'resp_id'),
        Index('idx_eval_judger', 'judger_id'),
        Index('idx_eval_ctx_resp', 'ctx_id', 'resp_id'),
        Index('idx_eval_grade', 'grade'),
    )
