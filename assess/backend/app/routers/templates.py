from fastapi import APIRouter, HTTPException, Body
from pathlib import Path
from typing import Dict, Any
import json

from app.utils.schema_utils import extract_json_paths

router = APIRouter()


@router.get("/json-schemas")
def get_json_schema_templates():
    """
    Get predefined JSON Schema templates for judge output formats.

    Returns a list of templates with:
    - template_id: Unique identifier
    - name: Display name
    - description: Template description
    - schema: JSON Schema object
    - default_field_path: Recommended field path for grade extraction
    - grade_type: "int" or "string"
    - grade_scale: Scale description (e.g., "1-5", "pass-fail")
    """
    try:
        template_file = Path(__file__).parent.parent / "data" / "json_schema_templates.json"

        if not template_file.exists():
            raise HTTPException(
                status_code=500,
                detail="Template file not found"
            )

        with open(template_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        return data

    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Invalid JSON in template file: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load templates: {str(e)}"
        )


@router.post("/extract-fields")
def extract_schema_fields(json_schema: Dict[str, Any] = Body(...)):
    """
    Extract all primitive field paths from a JSON Schema.

    This endpoint analyzes a JSON Schema and returns all the paths
    to primitive (non-object) fields using JSONPath notation.

    Request body:
    {
        "json_schema": {
            "type": "object",
            "properties": {
                "grade": {"type": "integer"},
                "details": {
                    "type": "object",
                    "properties": {
                        "score": {"type": "number"}
                    }
                }
            }
        }
    }

    Response:
    {
        "paths": [
            {"path": "$.grade", "type": "integer", "description": ""},
            {"path": "$.details.score", "type": "number", "description": ""}
        ]
    }
    """
    try:
        if not json_schema:
            raise HTTPException(
                status_code=400,
                detail="JSON schema is required"
            )

        # Extract field paths
        paths = extract_json_paths(json_schema)

        return {"paths": paths}

    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to extract fields: {str(e)}"
        )
