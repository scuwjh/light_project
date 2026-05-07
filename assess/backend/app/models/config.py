from sqlalchemy import Column, String, JSON, Boolean, Index
from sqlalchemy.dialects.mysql import CHAR
from app.core.database import Base


class SystemConfig(Base):
    """System configuration model - Stores dropdown options and system settings"""

    __tablename__ = "system_configs"

    config_id = Column(CHAR(36), primary_key=True)
    config_type = Column(String(50), nullable=False, index=True)  # 'model', 'model_version', 'prompt_version', 'judger'
    config_key = Column(String(100), nullable=False, index=True)  # Unique identifier
    config_value = Column(JSON, nullable=False)  # {display_name, description, metadata}
    is_active = Column(Boolean, default=True, nullable=False)
    meta = Column(JSON, nullable=False)  # {created_at, updated_at, created_by}

    __table_args__ = (
        Index('idx_config_type_key', 'config_type', 'config_key', unique=True),
        Index('idx_config_active', 'is_active'),
    )
