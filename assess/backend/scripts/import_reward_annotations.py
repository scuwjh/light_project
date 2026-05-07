#!/usr/bin/env python3
"""
Import reward model annotations from JSONL file into human_annotations table.

This script reads reward_samples.eval.merged.with_reason.jsonl and creates
human annotations with annotator="reward" for each response that matches
the reply_text.
"""

import json
import sys
import os
from typing import Dict, Any
import time

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import SessionLocal
from app.models.response import Response
from app.models.ctx import Ctx
from app.models.human_annotation import HumanAnnotation
from app.utils import generate_uuid


def load_jsonl(file_path: str):
    """Load JSONL file line by line"""
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def find_response_by_content(db, ctx_id: str, content: str) -> Response:
    """
    Find response by ctx_id and content match.

    Args:
        db: Database session
        ctx_id: Context ID
        content: Response content to match

    Returns:
        Response object or None
    """
    # Try exact match first
    response = db.query(Response).filter(
        Response.ctx_id == ctx_id,
        Response.content == content
    ).first()

    if response:
        return response

    # Try fuzzy match (strip whitespace)
    responses = db.query(Response).filter(
        Response.ctx_id == ctx_id
    ).all()

    content_stripped = content.strip()
    for resp in responses:
        if resp.content.strip() == content_stripped:
            return resp

    return None


def import_annotations(jsonl_path: str, dry_run: bool = False):
    """
    Import annotations from JSONL file.

    Args:
        jsonl_path: Path to JSONL file
        dry_run: If True, don't actually insert into database
    """
    db = SessionLocal()

    total_records = 0
    total_samples = 0
    created_annotations = 0
    skipped_no_match = 0
    skipped_exists = 0
    errors = []

    print("=" * 60)
    print("Importing Reward Model Annotations")
    print("=" * 60)
    print(f"Source file: {jsonl_path}")
    print(f"Dry run: {dry_run}")
    print()

    try:
        for record in load_jsonl(jsonl_path):
            total_records += 1

            # Get msc_dict to match context
            msc_dict = record.get('msc_dict', [])

            # Find matching context by msc_dict
            # We need to match the context first
            ctx = None

            # Try to find context by comparing msc_dict
            # For now, we'll use a simpler approach: match by the first few messages
            # This is a placeholder - you may need a better matching strategy

            # Process each reward sample
            reward_samples = record.get('reward_samples', [])

            for sample in reward_samples:
                total_samples += 1

                reply_text = sample.get('reply_text', '')
                reply_score = sample.get('reply_score', '').upper()  # P/N/M
                reason = sample.get('reason', '')

                if not reply_text or not reply_score:
                    print(f"  [SKIP] Empty reply_text or reply_score")
                    skipped_no_match += 1
                    continue

                # Search for response by content across all contexts
                response = db.query(Response).filter(
                    Response.content == reply_text
                ).first()

                if not response:
                    # Try fuzzy match
                    all_responses = db.query(Response).limit(10000).all()
                    reply_text_stripped = reply_text.strip()

                    for resp in all_responses:
                        if resp.content.strip() == reply_text_stripped:
                            response = resp
                            break

                if not response:
                    print(f"  [SKIP] No matching response found for: {reply_text[:50]}...")
                    skipped_no_match += 1
                    continue

                # Check if annotation already exists
                existing = db.query(HumanAnnotation).filter(
                    HumanAnnotation.resp_id == response.resp_id,
                    HumanAnnotation.annotator == "reward"
                ).first()

                if existing:
                    print(f"  [EXISTS] Annotation already exists for resp_id: {response.resp_id[:8]}...")
                    skipped_exists += 1
                    continue

                # Create annotation
                annotation = HumanAnnotation(
                    annotation_id=generate_uuid(),
                    ctx_id=response.ctx_id,
                    resp_id=response.resp_id,
                    annotator="reward",
                    grade=reply_score,  # P/N/M
                    reasoning=reason,
                    meta={
                        "created_at": int(time.time()),
                        "source": "reward_samples.eval.merged.with_reason.jsonl",
                        "msg_idx": sample.get('msg_idx')
                    }
                )

                if not dry_run:
                    db.add(annotation)
                    created_annotations += 1

                    # Commit every 100 annotations
                    if created_annotations % 100 == 0:
                        db.commit()
                        print(f"  [PROGRESS] Created {created_annotations} annotations...")
                else:
                    created_annotations += 1
                    print(f"  [DRY RUN] Would create annotation: resp_id={response.resp_id[:8]}, grade={reply_score}")

        # Final commit
        if not dry_run:
            db.commit()
            print(f"\n  [COMMIT] Final commit completed")

        # Summary
        print("\n" + "=" * 60)
        print("Import Summary")
        print("=" * 60)
        print(f"Total records processed: {total_records}")
        print(f"Total reward samples: {total_samples}")
        print(f"Annotations created: {created_annotations}")
        print(f"Skipped (no match): {skipped_no_match}")
        print(f"Skipped (already exists): {skipped_exists}")
        print(f"Errors: {len(errors)}")

        if errors:
            print("\nErrors:")
            for error in errors[:10]:  # Show first 10 errors
                print(f"  - {error}")

        print("=" * 60)

    except Exception as e:
        print(f"\nError during import: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()

    finally:
        db.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Import reward model annotations")
    parser.add_argument(
        "--file",
        default="/data/wangjiahao/wjh_project/assess/reward_samples.eval.merged.with_reason.jsonl",
        help="Path to JSONL file"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run mode (don't insert into database)"
    )

    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"Error: File not found: {args.file}")
        sys.exit(1)

    import_annotations(args.file, dry_run=args.dry_run)
