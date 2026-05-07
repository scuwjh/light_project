from sqlalchemy import Column, String, Text, JSON, Index
from sqlalchemy.dialects.mysql import CHAR
from app.core.database import Base


class Ctx(Base):
    """Context model - Conversation contexts to evaluate"""

    __tablename__ = "contexts"

    ctx_id = Column(CHAR(36), primary_key=True)
    msc_prompt = Column(Text, nullable=False)
    input = Column(JSON, nullable=False)
    note = Column(Text, nullable=True)
    tags = Column(JSON, nullable=False, default=list)
    meta = Column(JSON, nullable=False)

    __table_args__ = (
        Index('idx_ctx_tags', 'tags', mysql_length=255),
    )
