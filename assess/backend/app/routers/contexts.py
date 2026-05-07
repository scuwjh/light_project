from fastapi import APIRouter, Depends, HTTPException, Body, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.core.database import get_db
from app.models.ctx import Ctx
from app.utils.uuid_generator import generate_uuid

router = APIRouter()


@router.post("/batch-import")
def batch_import_contexts(
    contexts: List[Dict[str, Any]] = Body(...),
    db: Session = Depends(get_db)
):
    """
    Batch import contexts from JSON/JSONL file.
    Returns created ctx_ids for immediate use in task creation.

    Expected format:
    [
        {
            "msc_prompt": "User: question\nAssistant: ",
            "input": {
                "msc_dict": [...],
                "strategy": "customer_service",
                "order_datetime": "2024-01-01T10:00:00"
            },
            "note": "Optional note",
            "tags": ["tag1", "tag2"]
        }
    ]
    """
    if not contexts or len(contexts) == 0:
        raise HTTPException(status_code=400, detail="No contexts provided")

    created_ids = []
    errors = []

    try:
        for idx, ctx_data in enumerate(contexts):
            try:
                # Validate required fields
                if "msc_prompt" not in ctx_data:
                    errors.append({
                        "index": idx,
                        "error": "Missing required field 'msc_prompt'"
                    })
                    continue

                # Create new context
                new_ctx = Ctx(
                    ctx_id=generate_uuid(),
                    msc_prompt=ctx_data.get("msc_prompt", ""),
                    input=ctx_data.get("input", {}),
                    note=ctx_data.get("note"),
                    tags=ctx_data.get("tags", []),
                    meta={
                        "created_at": int(datetime.utcnow().timestamp()),
                        "source": "import"
                    }
                )

                db.add(new_ctx)
                created_ids.append(new_ctx.ctx_id)

            except Exception as e:
                errors.append({
                    "index": idx,
                    "error": str(e)
                })

        # Commit all successfully created contexts
        if created_ids:
            db.commit()

        return {
            "created_count": len(created_ids),
            "ctx_ids": created_ids,
            "errors": errors
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Batch import failed: {str(e)}")


@router.get("/list")
def get_contexts_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    tags: Optional[List[str]] = Query(None),
    keywords: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Get paginated list of all contexts (not filtered by task).
    Used for context selection in task creation.
    """
    try:
        query = db.query(Ctx)

        # Filter by tags if provided
        if tags and len(tags) > 0:
            for tag in tags:
                query = query.filter(Ctx.tags.contains([tag]))

        # Filter by keywords if provided
        if keywords:
            query = query.filter(
                Ctx.msc_prompt.contains(keywords) |
                Ctx.note.contains(keywords)
            )

        # Get total count
        total = query.count()

        # Pagination
        offset = (page - 1) * page_size
        items = query.order_by(Ctx.ctx_id.desc()).offset(offset).limit(page_size).all()

        # Convert to dict
        result_items = []
        for ctx in items:
            result_items.append({
                "ctx_id": ctx.ctx_id,
                "msc_prompt": ctx.msc_prompt,
                "input": ctx.input,
                "note": ctx.note,
                "tags": ctx.tags,
                "meta": ctx.meta
            })

        return {
            "items": result_items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch contexts: {str(e)}")
