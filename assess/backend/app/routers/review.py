from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
from app.core.database import get_db
from app.models.task import Task
from app.models.ctx import Ctx
from app.models.response import Response
from app.models.judger import Judger
from app.models.evaluation import Evaluation

router = APIRouter()


@router.get("/list")
def get_review_list(
    task_id: str = Query(..., description="Task ID (required)"),
    judger_id: Optional[str] = Query(None, description="Filter by judger"),
    review_status: Optional[str] = Query(None, description="reviewed | unreviewed"),
    conflict_only: Optional[bool] = Query(False, description="Only show conflicts (human_grade != machine_grade)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db)
):
    """
    Get list of evaluations for review (evaluations that have raw_judge from LLM).

    Filters:
    - task_id: Required - filter by task
    - judger_id: Optional - filter by judger
    - review_status: reviewed (has human_review) | unreviewed (no human_review)
    - conflict_only: Only show where human_grade != machine_grade
    """
    # Verify task exists
    task = db.query(Task).filter(Task.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    # Build query - evaluations that have raw_judge (LLM output)
    query = db.query(
        Evaluation.eval_id,
        Evaluation.ctx_id,
        Evaluation.resp_id,
        Evaluation.grade,
        Evaluation.human_review,
        Evaluation.raw_judge,
        Ctx.msc_prompt,
        Ctx.tags,
        Response.content
    ).join(
        Ctx, Evaluation.ctx_id == Ctx.ctx_id
    ).join(
        Response, and_(
            Evaluation.resp_id == Response.resp_id,
            Evaluation.ctx_id == Response.ctx_id
        )
    ).filter(
        Evaluation.raw_judge.isnot(None)  # Must have LLM output
    )

    # Filter by task's ctx_ids
    if task.ctx_ids:
        query = query.filter(Ctx.ctx_id.in_(task.ctx_ids))

    # Filter by judger
    if judger_id:
        query = query.filter(Evaluation.judger_id == judger_id)

    # Filter by review status
    if review_status == "reviewed":
        query = query.filter(Evaluation.human_review.isnot(None))
    elif review_status == "unreviewed":
        query = query.filter(Evaluation.human_review.is_(None))

    # Filter by conflicts
    if conflict_only:
        # Only show where human_review.grade exists and differs from machine grade
        query = query.filter(
            and_(
                Evaluation.human_review.isnot(None),
                Evaluation.grade.isnot(None),
                func.json_extract(Evaluation.human_review, '$.grade') != Evaluation.grade
            )
        )

    # Get total count
    total = query.count()

    # Apply pagination
    offset = (page - 1) * page_size
    results = query.offset(offset).limit(page_size).all()

    # Format response
    items = []
    for row in results:
        human_grade = row.human_review.get("grade") if row.human_review else None
        items.append({
            "eval_id": row.eval_id,
            "ctx_id": row.ctx_id,
            "resp_id": row.resp_id,
            "ctx_preview": row.msc_prompt[:200] if row.msc_prompt else "",
            "response_preview": row.content[:200] if row.content else "",
            "machine_grade": row.grade,
            "human_grade": human_grade,
            "has_conflict": (row.grade is not None and human_grade is not None and row.grade != human_grade),
            "has_human_review": row.human_review is not None,
            "tags": row.tags
        })

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items
    }


@router.get("/detail/{eval_id}")
def get_review_detail(
    eval_id: str,
    db: Session = Depends(get_db)
):
    """
    Get detailed information for reviewing an evaluation.

    Returns:
    - Full context
    - Full response
    - LLM raw output (raw_judge.output and raw_judge.think)
    - Parsed machine grade
    - Existing human review if any
    - Task configuration (for grade scale)
    """
    # Get evaluation with joins
    evaluation = db.query(Evaluation).filter(Evaluation.eval_id == eval_id).first()
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    # Get context
    ctx = db.query(Ctx).filter(Ctx.ctx_id == evaluation.ctx_id).first()
    if not ctx:
        raise HTTPException(status_code=404, detail="Context not found")

    # Get response
    response = db.query(Response).filter(
        Response.resp_id == evaluation.resp_id,
        Response.ctx_id == evaluation.ctx_id
    ).first()
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")

    # Get judger info if available
    judger = None
    if evaluation.judger_id:
        judger = db.query(Judger).filter(Judger.judger_id == evaluation.judger_id).first()

    # Format response
    return {
        "eval_id": evaluation.eval_id,
        "ctx": {
            "ctx_id": ctx.ctx_id,
            "msc_prompt": ctx.msc_prompt,
            "input": ctx.input,
            "note": ctx.note,
            "tags": ctx.tags,
            "meta": ctx.meta
        },
        "response": {
            "resp_id": response.resp_id,
            "content": response.content,
            "producer": response.producer,
            "meta": response.meta
        },
        "evaluation": {
            "eval_id": evaluation.eval_id,
            "raw_judge": evaluation.raw_judge,  # {output, think}
            "grade_parse": evaluation.grade_parse,
            "machine_grade": evaluation.grade,
            "human_review": evaluation.human_review,
            "meta": evaluation.meta
        },
        "judger": {
            "judger_id": judger.judger_id,
            "name": judger.name,
            "meta": judger.meta
        } if judger else None
    }


@router.put("/update/{eval_id}")
def update_review(
    eval_id: str,
    grade: int,
    note: Optional[str] = None,
    reviewer: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Update human review for an evaluation.

    Body:
    - grade: Human-assigned grade (required)
    - note: Review notes (optional)
    - reviewer: Reviewer name (optional)
    """
    import time

    # Get evaluation
    evaluation = db.query(Evaluation).filter(Evaluation.eval_id == eval_id).first()
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    # Update human_review
    evaluation.human_review = {
        "grade": grade,
        "note": note or "",
        "reviewer": reviewer or "Anonymous",
        "reviewed_at": int(time.time())
    }

    db.commit()
    db.refresh(evaluation)

    return {
        "success": True,
        "eval_id": evaluation.eval_id,
        "human_review": evaluation.human_review
    }
