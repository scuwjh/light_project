"""Evaluation API endpoints."""

import asyncio
import os
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from models.schemas import (
    EvaluationRequest,
    EvaluationResponse,
    EvaluationStatus,
)
from services.evaluator import evaluator
from src.agent.config import RULE_NAME_MAP

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.post("/start", response_model=EvaluationResponse)
async def start_evaluation(request: EvaluationRequest) -> EvaluationResponse:
    """
    Start a new evaluation task.

    If the report file already exists, returns immediately with a cached result.
    Returns a task_id that can be used to check status and get results.
    """
    # Validate file exists
    data_dir = Path(__file__).parent.parent.parent / "data"
    filepath = data_dir / request.file_id

    if not filepath.exists():
        raise HTTPException(status_code=404, detail=f"文件不存在: {request.file_id}")

    # Start evaluation for each rule (only first rule if multiple exist to avoid duplicates)
    # This allows users to re-run evaluation by selecting different rules
    rule_ids = request.rule_ids
    first_rule_id = rule_ids[0] if rule_ids else None

    # Check if report already exists for the first rule
    existing_report = evaluator.check_report_exists(
        request.file_id, first_rule_id, request.evaluation_count
    )

    # Start evaluation (run in background)
    task_id = evaluator.start_evaluation(
        file_id=request.file_id,
        rule_id=first_rule_id,
        evaluation_count=request.evaluation_count,
    )

    # Check the status after starting
    status = evaluator.get_task_status(task_id)
    if status and status.status.value == "completed" and status.report_file:
        # Report was cached
        return EvaluationResponse(
            task_id=task_id,
            message="报告已存在，使用缓存",
        )

    return EvaluationResponse(
        task_id=task_id,
        message="评估任务已启动，请稍后查询评估结果",
    )


@router.get("/{task_id}/status", response_model=EvaluationStatus)
async def get_evaluation_status(task_id: str) -> EvaluationStatus:
    """Get the status of an evaluation task."""
    status = evaluator.get_task_status(task_id)
    if not status:
        raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
    return status


@router.get("/{task_id}/result")
async def download_evaluation_result(task_id: str):
    """Download the evaluation result file."""
    result_file = evaluator.get_result_file(task_id)
    if not result_file:
        raise HTTPException(status_code=404, detail="评估未完成或结果不存在")

    output_dir = Path(__file__).parent.parent.parent / "outputs" / "eval_runs"
    filepath = output_dir / result_file

    if not filepath.exists():
        raise HTTPException(status_code=404, detail=f"结果文件不存在: {result_file}")

    return FileResponse(
        path=str(filepath),
        filename=result_file,
        media_type="application/json",
    )


@router.get("/{task_id}/report")
async def download_evaluation_report(task_id: str):
    """Download the evaluation Markdown report."""
    report_file = evaluator.get_report_file(task_id)
    if not report_file:
        raise HTTPException(status_code=404, detail="评估未完成或报告不存在")

    output_dir = Path(__file__).parent.parent.parent / "outputs" / "reports"
    filepath = output_dir / report_file

    if not filepath.exists():
        raise HTTPException(status_code=404, detail=f"报告文件不存在: {report_file}")

    return FileResponse(
        path=str(filepath),
        filename=report_file,
        media_type="text/markdown",
    )


@router.get("/reports")
async def list_reports():
    """List all evaluation reports."""
    reports_dir = Path(__file__).parent.parent.parent / "outputs" / "reports"
    eval_runs_dir = Path(__file__).parent.parent.parent / "outputs" / "eval_runs"

    reports = []
    if reports_dir.exists():
        for filename in sorted(reports_dir.iterdir(), reverse=True):
            if filename.is_file() and filename.suffix == '.md':
                # Parse filename: {rule}+{file}+{count}.md
                name = filename.stem
                parts = name.split('+')
                if len(parts) >= 3:
                    rule = parts[0]
                    # The file part might contain '+' so we join the middle parts
                    file_part = '+'.join(parts[1:-1]) if len(parts) > 3 else parts[1]
                    count = parts[-1]

                    # Clean file name the same way as evaluator.py does (remove batch_ prefix)
                    cleaned_file_part = file_part.replace('batch_', '').replace('1.6.9B_', '')

                    # Check if corresponding JSON exists
                    # Try multiple combinations: cleaned file name, with/without batch_ prefix
                    json_cn_name = RULE_NAME_MAP.get(rule, rule)
                    json_exists = False
                    for file_variant in [cleaned_file_part, file_part]:
                        for rule_variant in [json_cn_name, rule]:
                            json_filename = f"{rule_variant}+{file_variant}+{count}.json"
                            if (eval_runs_dir / json_filename).exists():
                                json_exists = True
                                break
                        if json_exists:
                            break

                    # Get file stats
                    stat = filename.stat()
                    reports.append({
                        "filename": filename.name,
                        "rule": rule,
                        "file": file_part,
                        "count": int(count),
                        "status": "completed" if json_exists else "incomplete",
                        "size": stat.st_size,
                        "created_at": stat.st_ctime,
                    })

    return {"reports": reports}


@router.get("/reports/{filename}/download")
async def download_report_by_filename(filename: str):
    """Download a report by filename."""
    reports_dir = Path(__file__).parent.parent.parent / "outputs" / "reports"
    filepath = reports_dir / filename

    if not filepath.exists():
        raise HTTPException(status_code=404, detail=f"报告文件不存在: {filename}")

    return FileResponse(
        path=str(filepath),
        filename=filename,
        media_type="text/markdown",
    )


@router.delete("/reports/{filename}")
async def delete_report(filename: str):
    """Delete an evaluation report and its corresponding JSON file."""
    reports_dir = Path(__file__).parent.parent.parent / "outputs" / "reports"
    eval_runs_dir = Path(__file__).parent.parent.parent / "outputs" / "eval_runs"

    report_path = reports_dir / filename

    if not report_path.exists():
        raise HTTPException(status_code=404, detail=f"报告文件不存在: {filename}")

    # Parse filename to find corresponding JSON
    stem = report_path.stem
    parts = stem.split('+')
    if len(parts) >= 3:
        rule = parts[0]
        file_part = '+'.join(parts[1:-1]) if len(parts) > 3 else parts[1]
        count = parts[-1]

        # Clean file name the same way as evaluator.py does (remove batch_ prefix)
        cleaned_file_part = file_part.replace('batch_', '').replace('1.6.9B_', '')

        # Try both English and Chinese rule names, with both original and cleaned file names
        json_cn_name = RULE_NAME_MAP.get(rule, rule)
        deleted_json = False
        for file_variant in [cleaned_file_part, file_part]:
            for json_name in [json_cn_name, rule]:
                json_filename = f"{json_name}+{file_variant}+{count}.json"
                json_path = eval_runs_dir / json_filename
                if json_path.exists():
                    try:
                        json_path.unlink()
                        deleted_json = True
                    except Exception:
                        pass
                    break
            if deleted_json:
                break

    # Delete report
    try:
        report_path.unlink()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除报告失败: {str(e)}")

    return {"success": True, "message": f"已删除: {filename}"}
