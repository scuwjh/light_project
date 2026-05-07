"""
Utility functions for JSON Schema manipulation and field extraction.
"""
from typing import List, Dict, Any


def extract_json_paths(schema: dict, prefix: str = "$") -> List[Dict[str, Any]]:
    """
    Extract all primitive field paths from JSON Schema.

    Recursively traverses the schema and extracts paths to all primitive fields
    (non-object types) using JSONPath notation.

    Args:
        schema: JSON Schema dictionary
        prefix: Path prefix (default: "$" for root)

    Returns:
        List of dictionaries with keys:
        - path: JSONPath to the field (e.g., "$.grade", "$.result.score")
        - type: JSON type of the field (e.g., "integer", "string", "boolean")
        - description: Optional description from schema

    Example:
        >>> schema = {
        ...     "type": "object",
        ...     "properties": {
        ...         "grade": {"type": "integer"},
        ...         "details": {
        ...             "type": "object",
        ...             "properties": {
        ...                 "score": {"type": "number"}
        ...             }
        ...         }
        ...     }
        ... }
        >>> extract_json_paths(schema)
        [
            {"path": "$.grade", "type": "integer", "description": ""},
            {"path": "$.details.score", "type": "number", "description": ""}
        ]
    """
    paths = []

    # Check if this is an object with properties
    if schema.get("type") == "object" and "properties" in schema:
        for key, value in schema["properties"].items():
            path = f"{prefix}.{key}"

            # If the property is itself an object, recurse
            if value.get("type") == "object":
                paths.extend(extract_json_paths(value, path))
            else:
                # It's a primitive field - add to results
                paths.append({
                    "path": path,
                    "type": value.get("type", "unknown"),
                    "description": value.get("description", "")
                })

    return paths


def validate_json_schema(schema: dict) -> tuple[bool, str]:
    """
    Basic validation of JSON Schema structure.

    Args:
        schema: JSON Schema dictionary

    Returns:
        Tuple of (is_valid, error_message)
    """
    if not isinstance(schema, dict):
        return False, "Schema must be a dictionary"

    if "type" not in schema:
        return False, "Schema must have a 'type' field"

    if schema["type"] == "object" and "properties" not in schema:
        return False, "Object type schema must have 'properties'"

    return True, ""


def get_field_by_path(data: dict, json_path: str) -> Any:
    """
    Extract value from nested dictionary using JSONPath-like notation.

    Args:
        data: Dictionary to extract from
        json_path: Path like "$.grade" or "$.result.score"

    Returns:
        The value at the path, or None if not found

    Example:
        >>> data = {"grade": 5, "result": {"score": 85}}
        >>> get_field_by_path(data, "$.grade")
        5
        >>> get_field_by_path(data, "$.result.score")
        85
    """
    # Remove leading "$." if present
    if json_path.startswith("$."):
        json_path = json_path[2:]

    # Split path into parts
    parts = json_path.split(".")

    current = data
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None

    return current
