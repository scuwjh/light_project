#!/usr/bin/env python3
"""
Add a new evaluation rule to the system.

This script automates the process of:
1. Creating a new rule .py file from a markdown template
2. Registering the rule in src/agent/config.py

Usage:
    python add_rules.py <md_filename> <chinese_name> [--type TYPE]

Examples:
    python add_rules.py new_rule.md "新规则"
    python add_rules.py quality_check.md "质量检查" --type QUALITY
"""

import sys
import re
import argparse
from pathlib import Path

# Paths
SCRIPT_DIR = Path(__file__).parent
RAW_TEXT_DIR = SCRIPT_DIR / "raw_text"
RULES_DIR = SCRIPT_DIR / "rules"
CONFIG_FILE = SCRIPT_DIR.parent / "src" / "agent" / "config.py"

# Valid evaluation types
VALID_TYPES = ["VIOLATION", "QUALITY", "HYBRID"]


def validate_rule_name(rule_name: str) -> bool:
    """Validate rule name format (snake_case)."""
    return bool(re.match(r'^[a-z][a-z0-9_]*$', rule_name))


def extract_rule_name(md_filename: str) -> str:
    """Extract rule name from markdown filename."""
    # Remove .md extension
    name = md_filename.replace('.md', '')
    # Convert to snake_case if needed (basic conversion)
    name = name.lower().replace('-', '_').replace(' ', '_')
    return name


def create_rule_file(rule_name: str, md_content: str) -> Path:
    """
    Create a new rule Python file.

    Returns:
        Path to the created file
    """
    rule_file = RULES_DIR / f"{rule_name}.py"

    if rule_file.exists():
        raise FileExistsError(f"Rule file already exists: {rule_file}")

    # Generate Python file content
    py_content = f'''from pydantic import BaseModel

prompt = """
{md_content}
"""

class resp(BaseModel):
    """Response model for {rule_name} rule (Markdown output)."""
    pass
'''

    rule_file.write_text(py_content, encoding='utf-8')
    return rule_file


def find_insertion_position(lines: list[str], start_idx: int) -> int:
    """
    Find the correct alphabetical insertion position.

    Args:
        lines: List of lines to search
        start_idx: Starting index to search from

    Returns:
        Index where the new entry should be inserted
    """
    return start_idx


def insert_import(config_content: str, rule_name: str) -> str:
    """Insert import statement in alphabetical order."""
    # Find the import block
    import_pattern = r'(from prompts\.rules import \(\s*\n)((?:\s+\w+,\s*\n)+)(\s+\))'
    match = re.search(import_pattern, config_content)

    if not match:
        raise ValueError("Could not find import block in config.py")

    prefix = match.group(1)
    imports_block = match.group(2)
    suffix = match.group(3)

    # Parse existing imports
    import_lines = imports_block.strip().split('\n')
    imports = []
    for line in import_lines:
        line = line.strip()
        if line and line.endswith(','):
            imports.append(line[:-1].strip())

    # Add new import and sort
    imports.append(rule_name)
    imports.sort()

    # Rebuild import block
    new_imports = '\n'.join(f'        {imp},' for imp in imports)
    new_block = f'{prefix}{new_imports}\n{suffix}'

    return config_content[:match.start()] + new_block + config_content[match.end():]


def insert_registry_entry(config_content: str, rule_name: str) -> str:
    """Insert prompt registry entry in alphabetical order."""
    # Find the return dict in _load_prompt_registry
    pattern = r'(def _load_prompt_registry\(\).*?return \{\s*\n)((?:\s+"[^"]+": [^,]+,\s*\n)+)(\s+\})'
    match = re.search(pattern, config_content, re.DOTALL)

    if not match:
        raise ValueError("Could not find prompt registry return block")

    prefix = match.group(1)
    entries_block = match.group(2)
    suffix = match.group(3)

    # Parse existing entries
    entry_lines = entries_block.strip().split('\n')
    entries = []
    for line in entry_lines:
        line = line.strip()
        if line and ':' in line:
            key = line.split(':')[0].strip().strip('"')
            entries.append((key, line))

    # Add new entry
    new_entry = f'"{rule_name}": {rule_name}.prompt,'
    entries.append((rule_name, new_entry))

    # Sort by key
    entries.sort(key=lambda x: x[0])

    # Rebuild entries block
    new_entries = '\n'.join(f'        {entry[1]}' for entry in entries)
    new_block = f'{prefix}{new_entries}\n{suffix}'

    return config_content[:match.start()] + new_block + config_content[match.end():]


def insert_type_map_entry(config_content: str, rule_name: str, eval_type: str) -> str:
    """Insert evaluation type map entry in alphabetical order."""
    # Find the return dict in _load_evaluation_type_map
    pattern = r'(def _load_evaluation_type_map\(\).*?return \{\s*\n)((?:\s+"[^"]+": EvaluationType\.[^,]+,\s*\n)+)(\s+\})'
    match = re.search(pattern, config_content, re.DOTALL)

    if not match:
        raise ValueError("Could not find evaluation type map return block")

    prefix = match.group(1)
    entries_block = match.group(2)
    suffix = match.group(3)

    # Parse existing entries
    entry_lines = entries_block.strip().split('\n')
    entries = []
    for line in entry_lines:
        line = line.strip()
        if line and ':' in line:
            key = line.split(':')[0].strip().strip('"')
            entries.append((key, line))

    # Add new entry
    new_entry = f'"{rule_name}": EvaluationType.{eval_type},'
    entries.append((rule_name, new_entry))

    # Sort by key
    entries.sort(key=lambda x: x[0])

    # Rebuild entries block
    new_entries = '\n'.join(f'        {entry[1]}' for entry in entries)
    new_block = f'{prefix}{new_entries}\n{suffix}'

    return config_content[:match.start()] + new_block + config_content[match.end():]


def insert_name_map_entry(config_content: str, rule_name: str, chinese_name: str) -> str:
    """Insert rule name map entry in alphabetical order."""
    # Find RULE_NAME_MAP dict
    pattern = r'(RULE_NAME_MAP = \{\s*\n)((?:\s+"[^"]+": "[^"]+",\s*\n)+)(\})'
    match = re.search(pattern, config_content)

    if not match:
        raise ValueError("Could not find RULE_NAME_MAP")

    prefix = match.group(1)
    entries_block = match.group(2)
    suffix = match.group(3)

    # Parse existing entries
    entry_lines = entries_block.strip().split('\n')
    entries = []
    for line in entry_lines:
        line = line.strip()
        if line and ':' in line:
            key = line.split(':')[0].strip().strip('"')
            entries.append((key, line))

    # Add new entry
    new_entry = f'"{rule_name}": "{chinese_name}",'
    entries.append((rule_name, new_entry))

    # Sort by key
    entries.sort(key=lambda x: x[0])

    # Rebuild entries block
    new_entries = '\n'.join(f'    {entry[1]}' for entry in entries)
    new_block = f'{prefix}{new_entries}\n{suffix}'

    return config_content[:match.start()] + new_block + config_content[match.end():]


def update_config_file(rule_name: str, chinese_name: str, eval_type: str) -> None:
    """Update config.py with new rule registration."""
    # Read config file
    config_content = CONFIG_FILE.read_text(encoding='utf-8')
    original_content = config_content

    try:
        # Apply all modifications
        config_content = insert_import(config_content, rule_name)
        config_content = insert_registry_entry(config_content, rule_name)
        config_content = insert_type_map_entry(config_content, rule_name, eval_type)
        config_content = insert_name_map_entry(config_content, rule_name, chinese_name)

        # Write back
        CONFIG_FILE.write_text(config_content, encoding='utf-8')

    except Exception as e:
        # Rollback on error
        CONFIG_FILE.write_text(original_content, encoding='utf-8')
        raise RuntimeError(f"Failed to update config.py: {e}")


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description='Add a new evaluation rule to the system',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python add_rules.py new_rule.md "新规则"
  python add_rules.py quality_check.md "质量检查" --type QUALITY
        """
    )

    parser.add_argument('md_filename', help='Markdown filename in prompts/raw_text/')
    parser.add_argument('chinese_name', help='Chinese display name for the rule')
    parser.add_argument('--type', choices=VALID_TYPES, default='VIOLATION',
                        help='Evaluation type (default: VIOLATION)')

    args = parser.parse_args()

    print("=" * 60)
    print("🔧 Adding New Rule")
    print("=" * 60)

    # Extract rule name
    rule_name = extract_rule_name(args.md_filename)

    if not validate_rule_name(rule_name):
        print(f"❌ Invalid rule name: {rule_name}")
        print("   Rule names must be snake_case (lowercase with underscores)")
        return 1

    print(f"Rule name: {rule_name}")
    print(f"Chinese name: {args.chinese_name}")
    print(f"Evaluation type: {args.type}")
    print()

    # Check if MD file exists
    md_file = RAW_TEXT_DIR / args.md_filename
    if not md_file.exists():
        print(f"❌ Markdown file not found: {md_file}")
        return 1

    # Check if rule already exists
    rule_file = RULES_DIR / f"{rule_name}.py"
    if rule_file.exists():
        print(f"❌ Rule already exists: {rule_file}")
        print("   Please choose a different name or remove the existing rule first")
        return 1

    try:
        # Read markdown content
        md_content = md_file.read_text(encoding='utf-8')

        # Create rule file
        print(f"Creating rule file...")
        created_file = create_rule_file(rule_name, md_content)
        print(f"✅ Created: {created_file}")

        # Update config.py
        print(f"Updating config.py...")
        update_config_file(rule_name, args.chinese_name, args.type)
        print(f"✅ Updated config.py:")
        print(f"   - Added import: {rule_name}")
        print(f"   - Added to prompt registry")
        print(f"   - Added to evaluation type map ({args.type})")
        print(f"   - Added to rule name map: \"{args.chinese_name}\"")

        print()
        print("=" * 60)
        print(f"🎉 Rule '{rule_name}' successfully added!")
        print("=" * 60)
        print()
        print("Next steps:")
        print(f"1. Review the generated file: {created_file}")
        print(f"2. Test the rule: python single_judge_agent.py \"用{args.chinese_name}规则评估...\"")

        return 0

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
