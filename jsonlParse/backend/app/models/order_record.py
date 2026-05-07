from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, JSON
from sqlalchemy.sql import func
from app.core.database import Base


class OrderRecord(Base):
    """Order check record model"""
    __tablename__ = "order_records"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String(255), index=True, nullable=False)
    is_badcase = Column(Boolean, default=False, index=True)
    问题定位 = Column(String(100), index=True)
    model_id = Column(String(100), index=True)
    问题类型 = Column(JSON)  # Store as JSON array
    stage = Column(String(100), index=True)
    备注 = Column(Text)
    product = Column(String(100), index=True)
    msg_idx = Column(Integer)
    anno_by = Column(String(100), index=True)
    is_es_order = Column(Boolean, default=False, index=True)
    order_date = Column(String(50), index=True)
    anno_date = Column(String(50), index=True)
    ab_test_baseline = Column(String(100), index=True)
    ab_test_es_reply = Column(String(255))
    ab_test_reward = Column(String(255))
    候选集链接 = Column(JSON)
    LS链接 = Column(JSON)

    # Upload file tracking
    upload_filename = Column(String(255), index=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    def to_dict(self):
        """Convert model to dictionary"""
        return {
            "id": self.id,
            "order_id": self.order_id,
            "is_badcase": self.is_badcase,
            "问题定位": self.问题定位,
            "model_id": self.model_id,
            "问题类型": self.问题类型,
            "stage": self.stage,
            "备注": self.备注,
            "product": self.product,
            "msg_idx": self.msg_idx,
            "anno_by": self.anno_by,
            "is_es_order": self.is_es_order,
            "order_date": self.order_date,
            "anno_date": self.anno_date,
            "ab_test_baseline": self.ab_test_baseline,
            "ab_test_es_reply": self.ab_test_es_reply,
            "ab_test_reward": self.ab_test_reward,
            "候选集链接": self.候选集链接,
            "LS链接": self.LS链接,
            "upload_filename": self.upload_filename,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
