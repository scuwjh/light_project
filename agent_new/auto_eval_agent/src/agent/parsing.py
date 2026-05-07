"""
Text parsing utilities.

Provides conversation block parsing and case ID normalization.
"""

from __future__ import annotations

import re
from typing import TypedDict


class ParsedCase(TypedDict):
    """Parsed case structure."""
    case_id: str
    case_id_norm: str
    file_name: str
    content: str


def normalize_case_id(case_id: str) -> str:
    """
    Normalize conversation ID to handle various formats:

    - "conversation_conversation_001" → "1"
    - "conversation_1" → "1"
    - "001" → "1"
    - "1" → "1"

    Args:
        case_id: Raw case ID string

    Returns:
        Normalized case ID (numeric string)
    """
    cleaned = case_id.strip()
    if not cleaned:
        return cleaned

    # Extract all digit sequences
    digit_sequences = re.findall(r'\d+', cleaned)

    if digit_sequences:
        # Take the last digit sequence (most likely the actual ID)
        numeric_id = digit_sequences[-1]
        # Strip leading zeros
        return numeric_id.lstrip("0") or "0"

    # No digits found, return lowercased original
    return cleaned.lower()


def parse_conversation_blocks(text: str) -> list[ParsedCase]:
    """
    Parse conversation blocks from test result text.

    Blocks are separated by "====" lines.

    Args:
        text: Raw text containing conversation blocks

    Returns:
        List of parsed case dictionaries
    """
    blocks = re.split(r"\n=+\n", text.strip())
    cases: list[ParsedCase] = []

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        # Extract file name from block
        match = re.search(r"^file:\s*(\S+)", block, re.MULTILINE)
        file_name = match.group(1) if match else f"case_{len(cases) + 1}"

        # Extract case ID from file name
        id_match = re.search(r"conversation_(\d+)", file_name)
        case_id = id_match.group(1) if id_match else f"{len(cases) + 1:03d}"

        cases.append({
            "case_id": case_id,
            "case_id_norm": normalize_case_id(case_id),
            "file_name": file_name,
            "content": block,
        })

    return cases


def build_case_map(cases: list[ParsedCase]) -> dict[str, ParsedCase]:
    """
    Build a lookup map from normalized case ID to case.

    Args:
        cases: List of parsed cases

    Returns:
        Dict mapping normalized case ID to case
    """
    return {case["case_id_norm"]: case for case in cases}


def stringify_output(output_data: str | dict | object) -> str:
    """
    Convert various output types to string.

    Args:
        output_data: Input data (str, dict, or pydantic model)

    Returns:
        String representation
    """
    from pydantic import BaseModel

    if isinstance(output_data, BaseModel):
        import json
        return json.dumps(output_data.model_dump(), ensure_ascii=True)
    if isinstance(output_data, dict):
        import json
        return json.dumps(output_data, ensure_ascii=True)
    return str(output_data)
