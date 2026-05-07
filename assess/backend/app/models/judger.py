from sqlalchemy import Column, String, Text, JSON, Index
from sqlalchemy.dialects.mysql import CHAR
from app.core.database import Base


class Judger(Base):
    """Judger model - LLM judger configurations"""

    __tablename__ = "judgers"

    judger_id = Column(CHAR(36), primary_key=True)
    name = Column(String(255), nullable=False, unique=True, index=True)
    llm_backend = Column(JSON, nullable=False)
    prompt_template = Column(Text, nullable=False)
    meta = Column(JSON, nullable=True)

    __table_args__ = (
        Index('idx_judger_name', 'name'),
    )
