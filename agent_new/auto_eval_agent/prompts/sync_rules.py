#!/usr/bin/env python3
"""
Sync rule prompts from raw_text/.md files to rules/.py files.

Usage:
    python sync_rules.py                    # Sync all rules
    python sync_rules.py rush_order         # Sync specific rule
    python sync_rules.py rush_order time_frame  # Sync multiple rules
"""

import sys
import re
from pathlib import Path

# Paths
RAW_TEXT_DIR = Path(__file__).parent
RULES_DIR = RAW_TEXT_DIR / "rules"

# Rule file mapping
RULE_FILES = {
    "context_fit": "context_fit.py",
    "detail_description": "detail_description.py",
    "empathy_evaluate": "empathy_evaluate.py",
    "explore_question": "explore_question.py",
    "give_suggestion": "give_suggestion.py",
    "go_procedure": "go_procedure.py",
    "name_hallucination": "name_hallucination.py",
    "perspective_confusion": "perspective_confusion.py",
    "repeat_question": "repeat_question.py",
    "rush_order": "rush_order.py",
    "star_sign": "star_sign.py",
    "time_frame": "time_frame.py",
    "visual_image": "visual_image.py",
}


def get_rule_name_from_md(md_file: Path) -> str:
    """Extract rule name from .md filename."""
    return md_file.stem


def sync_rule(md_file: Path, py_file: Path) -> bool:
    """
    Sync content from .md file to .py file.

    Returns:
        True if sync was successful, False otherwise
    """
    # Read the .md file content
    try:
        md_content = md_file.read_text(encoding="utf-8")
    except Exception as e:
        print(f"  ❌ Error reading {md_file}: {e}")
        return False

    # Read the .py file
    try:
        py_content = py_file.read_text(encoding="utf-8")
    except Exception as e:
        print(f"  ❌ Error reading {py_file}: {e}")
        return False

    # Find the prompt = """...""" pattern and replace it
    # This regex matches: prompt = """ followed by any content until the closing """
    # We use DOTALL to match newlines, and we want to match the last """ to handle nested quotes

    # Pattern to match the existing prompt block
    pattern = r'(prompt\s*=\s*""")(.+?)(""")'

    def replace_prompt(match):
        return match.group(1) + md_content + match.group(3)

    new_py_content = re.sub(pattern, replace_prompt, py_content, flags=re.DOTALL)

    if new_py_content == py_content:
        print(f"  ⚠️  No prompt block found or no changes needed in {py_file.name}")
        return False

    # Write the updated content
    try:
        py_file.write_text(new_py_content, encoding="utf-8")
        print(f"  ✅ Updated {py_file.name}")
        return True
    except Exception as e:
        print(f"  ❌ Error writing to {py_file}: {e}")
        return False


def main():
    """Main function to sync rules."""
    # Get rule names from command line arguments
    if len(sys.argv) > 1:
        requested_rules = sys.argv[1:]
    else:
        requested_rules = list(RULE_FILES.keys())

    print("=" * 60)
    print("🔄 Syncing Rules from raw_text/ to rules/")
    print("=" * 60)

    if requested_rules:
        print(f"Rules to sync: {', '.join(requested_rules)}")
    print()

    synced_count = 0
    error_count = 0

    for rule_name in requested_rules:
        if rule_name not in RULE_FILES:
            print(f"❌ Unknown rule: {rule_name}")
            error_count += 1
            continue

        md_file = RAW_TEXT_DIR / f"{rule_name}.md"
        py_file = RULES_DIR / RULE_FILES[rule_name]

        print(f"Processing: {rule_name}")

        if not md_file.exists():
            print(f"  ❌ MD file not found: {md_file}")
            error_count += 1
            continue

        if not py_file.exists():
            print(f"  ❌ PY file not found: {py_file}")
            error_count += 1
            continue

        if sync_rule(md_file, py_file):
            synced_count += 1
        else:
            error_count += 1

    print()
    print("=" * 60)
    print(f"📊 Summary: {synced_count} synced, {error_count} errors")
    print("=" * 60)

    return 0 if error_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
