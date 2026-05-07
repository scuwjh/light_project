"""File management API endpoints."""

import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import List

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse

from models.schemas import FileInfo, UploadResponse, FileStatus

router = APIRouter(prefix="/api/files", tags=["files"])

# Data directory for uploaded files
DATA_DIR = Path(__file__).parent.parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)


@router.get("", response_model=List[FileInfo])
async def list_files() -> List[FileInfo]:
    """List all uploaded files."""
    files = []
    if DATA_DIR.exists():
        for filepath in DATA_DIR.iterdir():
            if filepath.is_file() and filepath.suffix in [".txt", ".json"]:
                stat = filepath.stat()
                files.append(
                    FileInfo(
                        id=filepath.name,
                        filename=filepath.name,
                        filepath=str(filepath),
                        uploaded_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                        size=stat.st_size,
                        status=FileStatus.READY,
                    )
                )
    return files


@router.post("/upload", response_model=UploadResponse)
async def upload_file(file: UploadFile = File(...)) -> UploadResponse:
    """Upload a new file."""
    # Validate file type
    if not file.filename.endswith((".txt", ".json")):
        return UploadResponse(
            success=False,
            message="仅支持 .txt 和 .json 格式的文件",
        )

    try:
        # Save file
        filepath = DATA_DIR / file.filename
        content = await file.read()

        # Check for duplicate
        if filepath.exists():
            return UploadResponse(
                success=False,
                message=f"文件 {file.filename} 已存在",
            )

        with open(filepath, "wb") as f:
            f.write(content)

        return UploadResponse(
            success=True,
            file=FileInfo(
                id=file.filename,
                filename=file.filename,
                filepath=str(filepath),
                uploaded_at=datetime.now().isoformat(),
                size=len(content),
                status=FileStatus.READY,
            ),
            message="文件上传成功",
        )
    except Exception as e:
        return UploadResponse(
            success=False,
            message=f"上传失败: {str(e)}",
        )


@router.get("/{file_id}")
async def get_file(file_id: str) -> FileResponse:
    """Download a file."""
    filepath = DATA_DIR / file_id
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(path=filepath, filename=file_id)
