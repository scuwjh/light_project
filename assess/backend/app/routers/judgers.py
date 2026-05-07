from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.core.database import get_db
from app.models.judger import Judger

router = APIRouter()


@router.get("/")
def list_judgers(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db)
):
    """List all judgers"""
    judgers = db.query(Judger).offset(skip).limit(limit).all()
    return judgers


@router.get("/{judger_id}")
def get_judger(judger_id: str, db: Session = Depends(get_db)):
    """Get judger by ID"""
    judger = db.query(Judger).filter(Judger.judger_id == judger_id).first()
    if not judger:
        raise HTTPException(status_code=404, detail="Judger not found")
    return judger
