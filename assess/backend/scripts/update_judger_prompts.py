#!/usr/bin/env python3
"""
Update all judger prompt templates to use P/N/M grading system.
"""

import sys
import os

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import SessionLocal
from app.models.config import SystemConfig

# New prompt template using P/N/M grading
NEW_PROMPT_TEMPLATE = """You are an expert evaluator for conversational AI responses.

Given the conversation history and a candidate response, evaluate the response quality using a three-level grading system.

Conversation:
{conversation}

Candidate Response:
{response}

Grading Criteria:
- P (Positive): High-quality response that is helpful, relevant, accurate, and well-structured
- N (Negative): Low-quality response with significant issues (irrelevant, inaccurate, unhelpful, or inappropriate)
- M (Mixed): Moderate quality response with both strengths and weaknesses, or ambiguous quality

Evaluate this response and provide:
1. A grade: P (Positive), N (Negative), or M (Mixed)
2. Brief reasoning for your grade (1-2 sentences)

Output MUST be in strict JSON format:
{{
    "score": "P",
    "reasoning": "Your explanation here"
}}

IMPORTANT:
- The "score" field MUST be exactly one of: "P", "N", or "M" (uppercase)
- Do not use any other values or formats
"""


def update_all_judgers():
    """Update all judger configurations with new P/N/M prompt template"""
    db = SessionLocal()

    try:
        judgers = db.query(SystemConfig).filter(
            SystemConfig.config_type == "judger"
        ).all()

        print(f"=== Updating {len(judgers)} Judger Configurations ===\n")

        updated_count = 0

        for judger in judgers:
            # Get a mutable copy of the config
            config_value = dict(judger.config_value) if judger.config_value else {}
            old_prompt = config_value.get("prompt_template", "")

            # Update prompt template
            config_value["prompt_template"] = NEW_PROMPT_TEMPLATE

            # IMPORTANT: Assign back to trigger SQLAlchemy update
            judger.config_value = config_value

            # Mark as modified
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(judger, 'config_value')

            updated_count += 1
            print(f"[{updated_count}/{len(judgers)}] Updated: {config_value.get('display_name', judger.config_key)}")

        # Commit all changes
        db.commit()

        print(f"\n=== Successfully Updated {updated_count} Judgers ===")
        print("\nNew Prompt Template:")
        print("-" * 60)
        print(NEW_PROMPT_TEMPLATE)
        print("-" * 60)

    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()

    finally:
        db.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Update judger prompt templates to P/N/M system")
    parser.add_argument("--confirm", action="store_true", help="Confirm the update (required)")

    args = parser.parse_args()

    if not args.confirm:
        print("Warning: This will update ALL judger prompt templates.")
        print("Please review the new template and run with --confirm flag to proceed.")
        print()
        print("New Template Preview:")
        print("=" * 60)
        print(NEW_PROMPT_TEMPLATE)
        print("=" * 60)
        sys.exit(0)

    update_all_judgers()
