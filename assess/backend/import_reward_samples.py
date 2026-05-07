#!/usr/bin/env python3
"""
Import reward_samples.eval.merged.with_reason.jsonl into database.
Creates both Ctx (contexts) and Response records, maintaining the 1:N relationship.
"""

import json
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any
from pathlib import Path

from app.core.database import SessionLocal
from app.models.ctx import Ctx
from app.models.response import Response
from app.utils.uuid_generator import generate_uuid


def extract_last_user_message(msc_dict: List[Dict]) -> str:
    """Extract last user message from msc_dict to create msc_prompt"""
    for msg in reversed(msc_dict):
        if msg.get("from_user"):
            user_text = msg.get("text", "")
            return f"User: {user_text}\nAssistant: "
    return ""


def infer_strategy(msc_dict: List[Dict]) -> str:
    """Infer conversation strategy from content"""
    all_text = " ".join(
        msg.get("text", "").lower()
        for msg in msc_dict
    )

    if any(word in all_text for word in ["订单", "发货", "退货", "物流"]):
        return "customer_service"
    elif any(word in all_text for word in ["推荐", "礼物", "购买"]):
        return "sales"
    elif any(word in all_text for word in ["咨询", "查询", "支付"]):
        return "pre_sales"

    return "general"


def timestamp_to_iso(ts_ms: int) -> str:
    """Convert millisecond timestamp to ISO 8601 format"""
    dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
    dt_cst = dt + timedelta(hours=8)
    return dt_cst.strftime("%Y-%m-%dT%H:%M:%S+08:00")


def create_context_from_record(record: Dict[str, Any], db) -> str:
    """Create Ctx record and return ctx_id"""
    msc_dict = record.get("msc_dict", [])
    info = record.get("info", {})

    ctx_id = generate_uuid()

    ctx = Ctx(
        ctx_id=ctx_id,
        msc_prompt=extract_last_user_message(msc_dict),
        input={
            "msc_dict": msc_dict,
            "strategy": infer_strategy(msc_dict),
            "order_datetime": timestamp_to_iso(msc_dict[0]["ts_ms"]) if msc_dict else None
        },
        note=f"Reward model sample - {info.get('source', 'unknown')}",
        tags=["reward_sample", info.get("source", "unknown")],
        meta={
            "source": info.get("source", "unknown"),
            "created_at": int(msc_dict[0]["ts_ms"] / 1000) if msc_dict else int(time.time()),
            "origin_msg_id": info.get("origin_msg_id"),
            "order_id": info.get("order_id")
        }
    )

    db.add(ctx)
    return ctx_id


def create_responses_from_record(record: Dict[str, Any], ctx_id: str, db) -> int:
    """
    Create Response records from reward_samples.
    Returns count of created responses.
    """
    reward_samples = record.get("reward_samples", [])
    created_count = 0

    for sample in reward_samples:
        resp_id = generate_uuid()

        # Extract response metadata
        msg_idx = sample.get("msg_idx")
        reply_text = sample.get("reply_text", "")
        reply_score = sample.get("reply_score", "")
        reason = sample.get("reason", "")

        response = Response(
            resp_id=resp_id,
            ctx_id=ctx_id,
            content=reply_text,
            producer={
                "type": "reward_sample",
                "msg_idx": msg_idx,
                "score": reply_score
            },
            meta={
                "reason": reason,
                "score": reply_score,
                "msg_idx": msg_idx,
                "imported_at": int(time.time())
            }
        )

        db.add(response)
        created_count += 1

    return created_count


def main():
    input_file = Path(__file__).parent.parent / "reward_samples.eval.merged.with_reason.jsonl"

    print(f"Reading from: {input_file}")
    print("=" * 80)

    db = SessionLocal()

    try:
        total_contexts = 0
        total_responses = 0

        with open(input_file, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    record = json.loads(line.strip())

                    # Create context
                    ctx_id = create_context_from_record(record, db)
                    total_contexts += 1

                    # Create responses from reward_samples
                    response_count = create_responses_from_record(record, ctx_id, db)
                    total_responses += response_count

                    if line_num % 10 == 0:
                        print(f"Processed {line_num} records...")

                except json.JSONDecodeError as e:
                    print(f"Warning: Skipping line {line_num} due to JSON error: {e}")
                except Exception as e:
                    print(f"Warning: Error processing line {line_num}: {e}")

        # Commit all changes
        db.commit()

        print("=" * 80)
        print(f"✓ Successfully imported:")
        print(f"  - {total_contexts} contexts")
        print(f"  - {total_responses} responses")
        print(f"  - Average {total_responses / total_contexts:.1f} responses per context")

    except Exception as e:
        db.rollback()
        print(f"✗ Error: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
