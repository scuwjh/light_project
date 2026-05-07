from sqlalchemy import Column, String, Text, JSON
from app.core.database import Base


class HumanAnnotation(Base):
    """Human annotation model for manual response grading"""
    __tablename__ = "human_annotations"

    annotation_id = Column(String(36), primary_key=True, index=True)
    ctx_id = Column(String(36), index=True, nullable=False)
    resp_id = Column(String(36), index=True, nullable=False)
    annotator = Column(String(100), nullable=False)  # Name of the person who annotated
    grade = Column(String(20), nullable=False)  # Grade given by annotator (P/N/M or other)
    reasoning = Column(Text, nullable=True)  # Reasoning for the annotation
    meta = Column(JSON, nullable=True)  # Additional metadata (e.g., timestamp, context)
