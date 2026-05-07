#!/usr/bin/env python3
"""
Script to convert markdown prompt files to Python modules.
Converts prompts/raw_text/*.md to prompts/*.py with proper structure.
"""

from pathlib import Path
import re


FILENAME_MAPPING = {
    "主动给建议.md": "proactive_advice.py",
    "探索性提问.md": "exploratory_questions.py",
    "探索性提问-2.md": "exploratory_questions_v2.py",
    "时间框架.md": "time_frame.py",
    "视角混淆.md": "perspective_confusion.py",
    "走流程.md": "process_adherence.py",
}


def read_markdown_file(filepath: Path) -> str:
    """Read markdown file content."""
    return filepath.read_text(encoding='utf-8')


def generate_python_file(prompt_content: str, output_name: str) -> str:

    prompt_content = prompt_content.replace('"""', r'\"\"\"')
    python_content = f'''from pydantic import BaseModel

prompt = """
{prompt_content}
"""

class resp(BaseModel):
    """Response model for {output_name.replace('.py', '')} evaluation."""
    analysis: str = ""
    summary: str = ""
'''

    return python_content


def convert_all_prompts():
    """Convert all markdown files in raw_text/ to Python modules."""

    # Get the script directory
    script_dir = Path(__file__).parent
    raw_text_dir = script_dir / "raw_text"

    if not raw_text_dir.exists():
        print(f"Error: {raw_text_dir} does not exist")
        return

    # Get all markdown files
    md_files = list(raw_text_dir.glob("*.md"))

    if not md_files:
        print(f"No markdown files found in {raw_text_dir}")
        return

    print(f"Found {len(md_files)} markdown files to convert")
    print("=" * 60)

    converted_count = 0

    for md_file in md_files:
        filename = md_file.name

        # Get the English filename
        if filename not in FILENAME_MAPPING:
            print(f"Warning: No mapping found for '{filename}', skipping...")
            continue

        output_filename = FILENAME_MAPPING[filename]
        output_path = script_dir / output_filename

        # Read markdown content
        try:
            prompt_content = read_markdown_file(md_file)
            print(f"\nConverting: {filename}")
            print(f"{output_filename}")

            python_content = generate_python_file(prompt_content, output_filename)

            output_path.write_text(python_content, encoding='utf-8')

            print(f"Successfully created {output_path}")
            converted_count += 1

        except Exception as e:
            print(f"Error converting {filename}: {e}")
            continue

    print("\n" + "=" * 60)
    print(f"Conversion complete: {converted_count}/{len(md_files)} files converted")
    print(f"Output directory: {script_dir}")

    if converted_count > 0:
        print("\nConverted files:")
        for filename in FILENAME_MAPPING.values():
            filepath = script_dir / filename
            if filepath.exists():
                print(f"- {filename}")


if __name__ == "__main__":
    convert_all_prompts()
