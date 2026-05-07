from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
import uuid

from app.core.database import get_db
from app.models.config import SystemConfig
from app.schemas.config import (
    ConfigCreate,
    ConfigUpdate,
    ConfigResponse,
    ConfigListResponse,
    ConfigOptionsResponse,
    ConfigOption
)

router = APIRouter()


@router.get("/options/{config_type}", response_model=ConfigOptionsResponse)
def get_config_options(
    config_type: str,
    active_only: bool = Query(True),
    db: Session = Depends(get_db)
):
    """Get all active options for a specific config type (models, versions, judgers)"""
    query = db.query(SystemConfig).filter(SystemConfig.config_type == config_type)

    if active_only:
        query = query.filter(SystemConfig.is_active == True)

    configs = query.all()

    # Return simplified format for dropdowns
    options = []
    for c in configs:
        config_val = c.config_value if isinstance(c.config_value, dict) else {}
        options.append(ConfigOption(
            key=c.config_key,
            label=config_val.get("display_name", c.config_key),
            value=c.config_key,
            metadata=config_val.get("metadata", {})
        ))

    return ConfigOptionsResponse(
        config_type=config_type,
        options=options
    )


@router.get("/", response_model=ConfigListResponse)
def list_configs(
    config_type: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db)
):
    """List all configurations with optional filtering"""
    query = db.query(SystemConfig)

    if config_type:
        query = query.filter(SystemConfig.config_type == config_type)

    total = query.count()
    configs = query.offset(skip).limit(limit).all()

    return ConfigListResponse(
        configs=configs,
        total=total
    )


@router.post("/", response_model=ConfigResponse)
def create_config(
    config: ConfigCreate,
    db: Session = Depends(get_db)
):
    """Create a new configuration"""
    # Check for duplicate
    existing = db.query(SystemConfig).filter(
        SystemConfig.config_type == config.config_type,
        SystemConfig.config_key == config.config_key
    ).first()

    if existing:
        raise HTTPException(status_code=400, detail="Configuration already exists")

    new_config = SystemConfig(
        config_id=str(uuid.uuid4()),
        config_type=config.config_type,
        config_key=config.config_key,
        config_value=config.config_value,
        is_active=config.is_active,
        meta={"created_at": int(datetime.utcnow().timestamp())}
    )

    db.add(new_config)
    db.commit()
    db.refresh(new_config)

    return new_config


@router.put("/{config_id}", response_model=ConfigResponse)
def update_config(
    config_id: str,
    config: ConfigUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing configuration"""
    db_config = db.query(SystemConfig).filter(SystemConfig.config_id == config_id).first()

    if not db_config:
        raise HTTPException(status_code=404, detail="Configuration not found")

    if config.config_value is not None:
        db_config.config_value = config.config_value
    if config.is_active is not None:
        db_config.is_active = config.is_active

    # Update meta
    if isinstance(db_config.meta, dict):
        db_config.meta["updated_at"] = int(datetime.utcnow().timestamp())
    else:
        db_config.meta = {"updated_at": int(datetime.utcnow().timestamp())}

    db.commit()
    db.refresh(db_config)

    return db_config


@router.delete("/{config_id}")
def delete_config(config_id: str, db: Session = Depends(get_db)):
    """Soft delete a configuration (set is_active to False)"""
    db_config = db.query(SystemConfig).filter(SystemConfig.config_id == config_id).first()

    if not db_config:
        raise HTTPException(status_code=404, detail="Configuration not found")

    db_config.is_active = False

    # Update meta
    if isinstance(db_config.meta, dict):
        db_config.meta["deleted_at"] = int(datetime.utcnow().timestamp())
    else:
        db_config.meta = {"deleted_at": int(datetime.utcnow().timestamp())}

    db.commit()

    return {"message": "Configuration deleted successfully"}
