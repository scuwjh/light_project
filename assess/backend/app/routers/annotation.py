from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_
from typing import Optional, List
from datetime import datetime

from app.core.database import get_db
from app.models.evaluation import Evaluation
from app.models.ctx import Ctx
from app.models.response import Response
from app.models.task import Task
from app.models.human_annotation import HumanAnnotation
from app.schemas.evaluation import AnnotationCreate, AnnotationUpdate, AnnotationListResponse
from app.schemas.response import JudgeRequest
from app.utils import generate_uuid

router = APIRouter()


@router.get("/list", response_model=AnnotationListResponse)
def get_annotation_list(
    task_id: str = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    grade_status: Optional[str] = Query(None),  # "annotated" | "unannotated"
    tags: Optional[List[str]] = Query(None),
    time_start: Optional[str] = Query(None),
    time_end: Optional[str] = Query(None),
    idx_start: Optional[int] = Query(None),
    idx_end: Optional[int] = Query(None),
    keywords: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Get paginated list of evaluation records for manual annotation.

    Filters:
    - grade_status: annotated (has human_review) or unannotated
    - tags: Filter contexts by tags
    - time_start/time_end: Filter by creation time
    - idx_start/idx_end: Filter by index range (for workload distribution)
    - keywords: Search in ctx or response content
    """
    # Get task to verify it exists and get ctx_ids
    task = db.query(Task).filter(Task.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    # Build query - start from Response, join with Ctx and Evaluation
    # This ensures we always have Response.ctx_id and Response.resp_id
    query = db.query(
        Response.ctx_id,
        Response.resp_id,
        Response.content,
        Ctx.msc_prompt,
        Ctx.tags,
        Evaluation.eval_id,
        Evaluation.grade,
        Evaluation.human_review,
        Evaluation.meta
    ).join(
        Ctx, Response.ctx_id == Ctx.ctx_id
    ).outerjoin(
        Evaluation, and_(
            Response.resp_id == Evaluation.resp_id,
            Response.ctx_id == Evaluation.ctx_id
        )
    )

    # Filter by task's ctx_ids
    if task.ctx_ids:
        query = query.filter(Ctx.ctx_id.in_(task.ctx_ids))

    # Apply filters
    if grade_status == "annotated":
        query = query.filter(Evaluation.human_review.isnot(None))
    elif grade_status == "unannotated":
        query = query.filter(
            or_(
                Evaluation.human_review.is_(None),
                Evaluation.eval_id.is_(None)
            )
        )

    if tags:
        # Filter contexts by tags
        for tag in tags:
            query = query.filter(func.json_contains(Ctx.tags, f'"{tag}"'))

    if keywords:
        # Search in ctx msc_prompt or response content
        keyword_filter = or_(
            Ctx.msc_prompt.like(f"%{keywords}%"),
            Response.content.like(f"%{keywords}%")
        )
        query = query.filter(keyword_filter)

    # Get total count
    total = query.count()

    # Apply pagination
    offset = (page - 1) * page_size
    results = query.offset(offset).limit(page_size).all()

    # Format response
    items = []
    for row in results:
        # row structure: ctx_id, resp_id, content, msc_prompt, tags, eval_id, grade, human_review, meta
        items.append({
            "ctx_id": row[0],  # Response.ctx_id
            "resp_id": row[1],  # Response.resp_id
            "ctx_preview": row[3][:200] if row[3] else "",  # Ctx.msc_prompt
            "response_preview": row[2][:200] if row[2] else "",  # Response.content
            "tags": row[4],  # Ctx.tags
            "eval_id": row[5],  # Evaluation.eval_id
            "grade": row[6],  # Evaluation.grade
            "has_human_review": row[7] is not None,  # Evaluation.human_review
            "human_grade": row[7].get("grade") if row[7] else None,
            "created_at": row[8].get("created_at") if row[8] else None  # Evaluation.meta
        })

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items
    }


@router.get("/context/{ctx_id}")
def get_context_detail(
    ctx_id: str,
    db: Session = Depends(get_db)
):
    """Get full context detail including input and msc_dict"""
    ctx = db.query(Ctx).filter(Ctx.ctx_id == ctx_id).first()
    if not ctx:
        raise HTTPException(status_code=404, detail="Context not found")

    return {
        "ctx_id": ctx.ctx_id,
        "msc_prompt": ctx.msc_prompt,
        "input": ctx.input,
        "note": ctx.note,
        "tags": ctx.tags,
        "meta": ctx.meta
    }


@router.get("/detail/{ctx_id}/{resp_id}")
def get_annotation_detail(
    ctx_id: str,
    resp_id: str,
    db: Session = Depends(get_db)
):
    """Get full detail for annotation: ctx + response + existing evaluation"""
    # Get context
    ctx = db.query(Ctx).filter(Ctx.ctx_id == ctx_id).first()
    if not ctx:
        raise HTTPException(status_code=404, detail="Context not found")

    # Get response
    response = db.query(Response).filter(Response.resp_id == resp_id).first()
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")

    # Get existing evaluation if any
    evaluation = db.query(Evaluation).filter(
        and_(
            Evaluation.ctx_id == ctx_id,
            Evaluation.resp_id == resp_id
        )
    ).first()

    return {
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
            "eval_id": evaluation.eval_id if evaluation else None,
            "grade": evaluation.grade if evaluation else None,
            "human_review": evaluation.human_review if evaluation else None,
            "meta": evaluation.meta if evaluation else None
        } if evaluation else None
    }


@router.post("/save")
def save_annotation(
    annotation: AnnotationCreate = Body(...),
    db: Session = Depends(get_db)
):
    """
    Save manual annotation.
    Creates new Evaluation with human_review.grade and note.
    """
    # Check if evaluation already exists
    existing_eval = db.query(Evaluation).filter(
        and_(
            Evaluation.ctx_id == annotation.ctx_id,
            Evaluation.resp_id == annotation.resp_id
        )
    ).first()

    if existing_eval:
        # Update existing evaluation
        existing_eval.human_review = annotation.human_review.dict()
        db.commit()
        db.refresh(existing_eval)
        return {"eval_id": existing_eval.eval_id, "message": "Annotation updated"}
    else:
        # Create new evaluation
        evaluation = Evaluation(
            eval_id=generate_uuid(),
            ctx_id=annotation.ctx_id,
            resp_id=annotation.resp_id,
            judger_id=None,  # Manual annotation without judger
            raw_judge=None,
            grade_parse=None,
            grade=None,  # No machine grade for manual annotation
            human_review=annotation.human_review.dict(),
            meta={"created_at": int(datetime.utcnow().timestamp())}
        )
        db.add(evaluation)
        db.commit()
        db.refresh(evaluation)
        return {"eval_id": evaluation.eval_id, "message": "Annotation created"}


@router.put("/update/{eval_id}")
def update_annotation(
    eval_id: str,
    annotation: AnnotationUpdate = Body(...),
    db: Session = Depends(get_db)
):
    """Update existing annotation"""
    evaluation = db.query(Evaluation).filter(Evaluation.eval_id == eval_id).first()
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    evaluation.human_review = annotation.human_review.dict()
    db.commit()
    db.refresh(evaluation)

    return {"eval_id": evaluation.eval_id, "message": "Annotation updated"}


# ============ New Endpoints for Redesigned Annotation Page ============

@router.get("/contexts/list")
def get_contexts_list(
    task_id: str = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    tags: Optional[List[str]] = Query(None),
    keywords: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Get paginated list of contexts with response count.
    New endpoint for redesigned annotation page.
    """
    task = db.query(Task).filter(Task.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    # Query contexts
    query = db.query(Ctx)

    if task.ctx_ids:
        query = query.filter(Ctx.ctx_id.in_(task.ctx_ids))

    if tags:
        for tag in tags:
            query = query.filter(func.json_contains(Ctx.tags, f'"{tag}"'))

    if keywords:
        query = query.filter(Ctx.msc_prompt.like(f"%{keywords}%"))

    total = query.count()
    offset = (page - 1) * page_size
    contexts = query.offset(offset).limit(page_size).all()

    # For each context, count responses
    items = []
    for ctx in contexts:
        response_count = db.query(Response).filter(Response.ctx_id == ctx.ctx_id).count()

        # Extract nested fields from JSON
        strategy = ctx.input.get("strategy") if isinstance(ctx.input, dict) else None
        order_datetime = ctx.input.get("order_datetime") if isinstance(ctx.input, dict) else None
        source = ctx.meta.get("source") if isinstance(ctx.meta, dict) else None

        items.append({
            "ctx_id": ctx.ctx_id,
            "uuid": ctx.ctx_id,  # Alias for display
            "strategy": strategy,
            "order_datetime": order_datetime,
            "tags": ctx.tags,
            "note": ctx.note,
            "source": source,
            "response_count": response_count
        })

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items
    }


@router.get("/responses/{ctx_id}")
def get_responses_by_context(
    ctx_id: str,
    db: Session = Depends(get_db)
):
    """Get all responses for a specific context (for Preview dialog)"""
    ctx = db.query(Ctx).filter(Ctx.ctx_id == ctx_id).first()
    if not ctx:
        raise HTTPException(status_code=404, detail="Context not found")

    responses = db.query(Response).filter(Response.ctx_id == ctx_id).all()

    result = []
    for resp in responses:
        producer = resp.producer if isinstance(resp.producer, dict) else {}
        decoding = producer.get("decoding", {}) if producer else {}

        # Get all evaluations for this response
        evaluations = db.query(Evaluation).filter(Evaluation.resp_id == resp.resp_id).all()

        eval_list = []
        for eval_record in evaluations:
            # Get judger display name from SystemConfig
            from app.models.config import SystemConfig
            judger = db.query(SystemConfig).filter(
                SystemConfig.config_type == "judger",
                SystemConfig.config_key == eval_record.judger_id
            ).first()

            judger_name = judger.config_value.get("display_name") if judger else eval_record.judger_id

            # Extract reasoning from raw_judge
            reasoning = None
            if eval_record.raw_judge and "output" in eval_record.raw_judge:
                import json
                try:
                    output = eval_record.raw_judge["output"]
                    if isinstance(output, str):
                        parsed = json.loads(output)
                        reasoning = parsed.get("reasoning") or parsed.get("reason") or parsed.get("explanation")
                    elif isinstance(output, dict):
                        reasoning = output.get("reasoning") or output.get("reason") or output.get("explanation")
                except:
                    pass

            # Get meta information
            meta = eval_record.meta if isinstance(eval_record.meta, dict) else {}

            eval_list.append({
                "eval_id": eval_record.eval_id,
                "judger_id": eval_record.judger_id,
                "judger_name": judger_name,
                "grade": eval_record.grade,
                "reasoning": reasoning,
                "model": meta.get("model"),
                "temperature": meta.get("temperature"),
                "prompt_content": meta.get("prompt_content"),  # Will add this in judgment_service
                "human_review": eval_record.human_review,
                "created_at": meta.get("created_at")
            })

        # Get human annotations for this response
        human_annotations = db.query(HumanAnnotation).filter(HumanAnnotation.resp_id == resp.resp_id).all()

        annotation_list = []
        for annotation in human_annotations:
            annotation_list.append({
                "annotation_id": annotation.annotation_id,
                "annotator": annotation.annotator,
                "grade": annotation.grade,
                "reasoning": annotation.reasoning,
                "created_at": annotation.meta.get("created_at") if isinstance(annotation.meta, dict) else None
            })

        result.append({
            "resp_id": resp.resp_id,
            "content": resp.content,
            "model": producer.get("model"),
            "model_version": producer.get("model_version"),
            "prompt_version": producer.get("prompt_version"),
            "temperature": decoding.get("temperature"),
            "top_p": decoding.get("top_p"),
            "created_at": resp.meta.get("created_at") if isinstance(resp.meta, dict) else None,
            "evaluations": eval_list,
            "human_annotations": annotation_list
        })

    return {
        "ctx_id": ctx_id,
        "responses": result
    }


@router.post("/responses/create")
def create_response(
    ctx_id: str = Body(...),
    content: str = Body(...),
    model: str = Body(...),
    model_version: Optional[str] = Body(None),
    prompt_version: Optional[str] = Body(None),
    temperature: float = Body(0.7),
    top_p: float = Body(0.9),
    db: Session = Depends(get_db)
):
    """Create a new response (from Edit dialog)"""
    # Verify context exists
    ctx = db.query(Ctx).filter(Ctx.ctx_id == ctx_id).first()
    if not ctx:
        raise HTTPException(status_code=404, detail="Context not found")

    # Create response
    new_response = Response(
        resp_id=generate_uuid(),
        ctx_id=ctx_id,
        content=content,
        producer={
            "model": model,
            "model_version": model_version,
            "prompt_version": prompt_version,
            "decoding": {
                "temperature": temperature,
                "top_p": top_p
            }
        },
        meta={"created_at": int(datetime.utcnow().timestamp())}
    )

    db.add(new_response)
    db.commit()
    db.refresh(new_response)

    return {
        "resp_id": new_response.resp_id,
        "message": "Response created successfully"
    }


@router.post("/responses/import")
def import_response_from_file(
    ctx_id: str = Body(...),
    file_content: str = Body(...),
    db: Session = Depends(get_db)
):
    """
    Import response from JSON/JSONL file content.
    Expects file_content to be a JSON string.
    """
    import json

    # Verify context exists
    ctx = db.query(Ctx).filter(Ctx.ctx_id == ctx_id).first()
    if not ctx:
        raise HTTPException(status_code=404, detail="Context not found")

    try:
        # Parse JSON
        data = json.loads(file_content)

        # Support both single object and array
        if not isinstance(data, list):
            data = [data]

        created_responses = []

        for item in data:
            # Extract required fields
            content = item.get("content") or item.get("response") or item.get("text")
            if not content:
                raise HTTPException(status_code=400, detail="Missing 'content' field in JSON")

            # Extract producer info
            producer_data = item.get("producer", {})
            if not isinstance(producer_data, dict):
                producer_data = {}

            producer = {
                "model": producer_data.get("model", "unknown"),
                "model_version": producer_data.get("model_version"),
                "prompt_version": producer_data.get("prompt_version"),
                "decoding": producer_data.get("decoding", {})
            }

            # Create response
            new_response = Response(
                resp_id=generate_uuid(),
                ctx_id=ctx_id,
                content=content,
                producer=producer,
                meta={
                    "created_at": int(datetime.utcnow().timestamp()),
                    "imported": True
                }
            )

            db.add(new_response)
            created_responses.append(new_response.resp_id)

        db.commit()

        return {
            "message": f"Successfully imported {len(created_responses)} response(s)",
            "response_ids": created_responses
        }

    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON format: {str(e)}")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")


@router.put("/contexts/{ctx_id}/note")
def update_context_note(
    ctx_id: str,
    note: str = Body(..., embed=True),
    db: Session = Depends(get_db)
):
    """Update context note (for inline editing)"""
    ctx = db.query(Ctx).filter(Ctx.ctx_id == ctx_id).first()
    if not ctx:
        raise HTTPException(status_code=404, detail="Context not found")

    ctx.note = note
    db.commit()
    db.refresh(ctx)

    return {"message": "Note updated successfully", "note": ctx.note}


@router.put("/responses/{resp_id}/note")
def update_response_note(
    resp_id: str,
    note: str = Body(..., embed=True),
    db: Session = Depends(get_db)
):
    """Update response note (for inline editing)"""
    response = db.query(Response).filter(Response.resp_id == resp_id).first()
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")

    response.note = note
    db.commit()
    db.refresh(response)

    return {"message": "Note updated successfully", "note": response.note}


@router.post("/responses/judge")
def judge_response(
    request: JudgeRequest = Body(...),
    db: Session = Depends(get_db)
):
    """
    Judge a response using selected judgers with their configurations.

    Each judger can have:
    - temperature: Controls randomness (0.0-1.0)
    - prompt_template_id: ID of the prompt template to use
    - prompt_content: The actual prompt content

    Returns judgment results with score and reasoning.
    Score categories are defined in the task's judge_output_spec.
    """
    import asyncio

    # Verify response exists
    response = db.query(Response).filter(Response.resp_id == request.resp_id).first()
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")

    # Verify context exists
    ctx = db.query(Ctx).filter(Ctx.ctx_id == request.ctx_id).first()
    if not ctx:
        raise HTTPException(status_code=404, detail="Context not found")

    # Initialize judgment service
    from app.services.judgment_service import JudgmentService
    judgment_service = JudgmentService()

    # Prepare judger configurations
    judger_configs = [
        {
            "judger_id": config.judger_id,
            "temperature": config.temperature,
            "prompt_template_id": config.prompt_template_id,
            "prompt_content": config.prompt_content
        }
        for config in request.judger_configs
    ]

    # Call async judgment service
    try:
        results = asyncio.run(
            judgment_service.judge_all_async(
                resp_id=request.resp_id,
                ctx_id=request.ctx_id,
                judger_configs=judger_configs,
                db=db
            )
        )
    except RuntimeError as e:
        if "event loop" in str(e).lower():
            # Fallback for nested event loop (if needed)
            try:
                import nest_asyncio
                nest_asyncio.apply()
                results = asyncio.run(
                    judgment_service.judge_all_async(
                        resp_id=request.resp_id,
                        ctx_id=request.ctx_id,
                        judger_configs=judger_configs,
                        db=db
                    )
                )
            except ImportError:
                # nest_asyncio not available, raise original error
                raise HTTPException(
                    status_code=500,
                    detail="Event loop conflict. Please install nest_asyncio: pip install nest-asyncio"
                )
        else:
            raise

    # Format results for frontend
    formatted_results = []
    for result in results:
        if result.get("error"):
            # Include error information
            formatted_results.append({
                "judger": result["judger"],
                "score": None,
                "reasoning": f"Error: {result['error']}",
                "config": result["config"]
            })
        else:
            formatted_results.append({
                "judger": result["judger"],
                "score": result["score"],
                "reasoning": result["reasoning"],
                "config": result["config"]
            })

    return {
        "resp_id": request.resp_id,
        "ctx_id": request.ctx_id,
        "results": formatted_results,
        "message": f"Successfully judged with {len(request.judger_configs)} judger(s)"
    }


@router.post("/evaluations/{eval_id}/human-review")
def update_human_review(
    eval_id: str,
    user_grade: Optional[int] = Body(None, ge=1, le=5),
    user_note: Optional[str] = Body(None),
    db: Session = Depends(get_db)
):
    """
    Update human review for an evaluation.

    Args:
        eval_id: Evaluation ID
        user_grade: User's rating of the LLM judgment (1-5)
        user_note: User's notes about the judgment
    """
    # Find the evaluation
    evaluation = db.query(Evaluation).filter(Evaluation.eval_id == eval_id).first()
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    # Update human_review field
    import time
    human_review = evaluation.human_review if isinstance(evaluation.human_review, dict) else {}

    if user_grade is not None:
        human_review["user_grade"] = user_grade

    if user_note is not None:
        human_review["user_note"] = user_note

    human_review["updated_at"] = int(time.time())

    evaluation.human_review = human_review
    db.commit()
    db.refresh(evaluation)

    return {
        "eval_id": eval_id,
        "human_review": human_review,
        "message": "Human review updated successfully"
    }


@router.post("/human-annotations/create")
def create_human_annotation(
    ctx_id: str = Body(...),
    resp_id: str = Body(...),
    annotator: str = Body(...),
    grade: str = Body(...),
    reasoning: str = Body(...),
    db: Session = Depends(get_db)
):
    """
    Create a new human annotation for a response.

    Args:
        ctx_id: Context ID
        resp_id: Response ID
        annotator: Name of the person annotating
        grade: Grade given (P/N/M or other)
        reasoning: Reasoning for the annotation
    """
    # Verify response exists
    response = db.query(Response).filter(Response.resp_id == resp_id).first()
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")

    # Create annotation
    import time
    annotation = HumanAnnotation(
        annotation_id=generate_uuid(),
        ctx_id=ctx_id,
        resp_id=resp_id,
        annotator=annotator,
        grade=grade,
        reasoning=reasoning,
        meta={
            "created_at": int(time.time())
        }
    )

    db.add(annotation)
    db.commit()
    db.refresh(annotation)

    return {
        "annotation_id": annotation.annotation_id,
        "message": "Human annotation created successfully"
    }
