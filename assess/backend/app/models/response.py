from sqlalchemy import Column, String, Text, JSON, Index
from sqlalchemy.dialects.mysql import CHAR
from app.core.database import Base


class Response(Base):
    """Response model - Model responses to evaluate"""

    __tablename__ = "responses"

    resp_id = Column(CHAR(36), primary_key=True)
    ctx_id = Column(CHAR(36), nullable=False, index=True)
    content = Column(Text, nullable=False)
    producer = Column(JSON, nullable=False)
    meta = Column(JSON, nullable=False)

    __table_args__ = (
        Index('idx_resp_ctx', 'ctx_id'),
    )
