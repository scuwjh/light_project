import json
import re
from typing import Dict, Any, Optional
from jsonschema import validate, ValidationError


class GradeParser:
    """Parse grades from LLM output using various methods"""

    def parse_grade(
        self,
        llm_output: str,
        method: str,
        extract_path: str,
        json_schema: Optional[Dict] = None,
        regex_pattern: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Parse grade from LLM output

        Args:
            llm_output: Raw LLM output string
            method: Parsing method (json_schema | regex | custom)
            extract_path: Path to grade field (e.g., "$.grade")
            json_schema: JSON schema for validation
            regex_pattern: Regex pattern for extraction

        Returns:
            {
                "success": bool,
                "grade": int | str | None,
                "raw_parsed": dict | None,
                "error": str | None
            }

        Methods:
        - json_schema: Parse as JSON and validate
        - regex: Extract using regex pattern
        - custom: Custom parsing logic
        """
        if method == "json_schema":
            return self._parse_json_schema(llm_output, extract_path, json_schema)
        elif method == "regex":
            return self._parse_regex(llm_output, regex_pattern or r"grade[:\s]+(\d+)", extract_path)
        elif method == "custom":
            return self._parse_custom(llm_output, extract_path)
        else:
            return {"success": False, "grade": None, "raw_parsed": None, "error": f"Unknown method: {method}"}

    def _parse_json_schema(
        self,
        output: str,
        extract_path: str,
        schema: Optional[Dict]
    ) -> Dict[str, Any]:
        """Parse JSON output with schema validation"""
        try:
            # Extract JSON (handle markdown code blocks)
            json_str = output.strip()
            if "```json" in output:
                json_str = output.split("```json")[1].split("```")[0].strip()
            elif "```" in output:
                # Try to extract from any code block
                parts = output.split("```")
                if len(parts) >= 3:
                    json_str = parts[1].strip()
                    # Remove language identifier if present
                    lines = json_str.split('\n')
                    if lines[0].strip() in ['json', 'JSON', '']:
                        json_str = '\n'.join(lines[1:])

            parsed = json.loads(json_str)

            # Validate schema
            if schema:
                validate(instance=parsed, schema=schema)

            # Extract grade using JSONPath-like syntax
            grade = self._extract_by_path(parsed, extract_path)

            return {
                "success": True,
                "grade": grade,
                "raw_parsed": parsed,
                "error": None
            }
        except (json.JSONDecodeError, ValidationError, KeyError) as e:
            return {
                "success": False,
                "grade": None,
                "raw_parsed": None,
                "error": f"JSON parsing error: {str(e)}"
            }

    def _parse_regex(
        self,
        output: str,
        pattern: str,
        extract_path: str
    ) -> Dict[str, Any]:
        """Parse using regex pattern"""
        try:
            match = re.search(pattern, output, re.MULTILINE | re.DOTALL | re.IGNORECASE)
            if not match:
                return {
                    "success": False,
                    "grade": None,
                    "raw_parsed": None,
                    "error": "No regex match found"
                }

            # Extract grade from capture group
            grade_str = match.group(1) if match.groups() else match.group(0)

            # Try to convert to int
            try:
                grade = int(grade_str)
            except ValueError:
                grade = grade_str

            return {
                "success": True,
                "grade": grade,
                "raw_parsed": {"match": match.group(0), "grade": grade},
                "error": None
            }
        except Exception as e:
            return {
                "success": False,
                "grade": None,
                "raw_parsed": None,
                "error": f"Regex parsing error: {str(e)}"
            }

    def _extract_by_path(self, data: Dict, path: str) -> Any:
        """Extract value from dict using JSONPath-like syntax ($.grade)"""
        if path.startswith("$."):
            path = path[2:]

        parts = path.split(".")
        current = data
        for part in parts:
            if isinstance(current, dict):
                current = current[part]
            elif isinstance(current, list):
                current = current[int(part)]
            else:
                raise KeyError(f"Cannot access {part} in {type(current)}")

        return current

    def _parse_custom(self, output: str, extract_path: str) -> Dict[str, Any]:
        """Custom parsing logic (placeholder for domain-specific parsing)"""
        # Try common patterns
        patterns = [
            r"grade[:\s]+(\d+)",
            r"score[:\s]+(\d+)",
            r"rating[:\s]+(\d+)",
            r"(\d+)\s*/\s*\d+",  # e.g., "3/5"
        ]

        for pattern in patterns:
            result = self._parse_regex(output, pattern, extract_path)
            if result["success"]:
                return result

        return {
            "success": False,
            "grade": None,
            "raw_parsed": None,
            "error": "No grade found with custom parsing"
        }
