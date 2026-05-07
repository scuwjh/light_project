#!/usr/bin/env python3
"""
Convert reward_samples.eval.merged.with_reason.jsonl to contexts format
for importing into the Create Task dialog.
"""

import json
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any
from pathlib import Path


def extract_last_user_message(msc_dict: List[Dict]) -> str:
    """Extract last user message from msc_dict to create msc_prompt"""
    for msg in reversed(msc_dict):
        if msg.get("from_user"):
            user_text = msg.get("text", "")
            return f"User: {user_text}\nAssistant: "
    return ""


def infer_strategy(msc_dict: List[Dict]) -> str:
    """Infer conversation strategy from content"""
    # Combine all text to analyze
    all_text = " ".join(
        msg.get("text", "").lower()
        for msg in msc_dict
    )

    # Keyword-based detection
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
    # Convert to +08:00 timezone (China Standard Time)
    dt_cst = dt + timedelta(hours=8)
    return dt_cst.strftime("%Y-%m-%dT%H:%M:%S+08:00")


def convert_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Convert single JSONL record to context format"""
    msc_dict = record.get("msc_dict", [])
    info = record.get("info", {})

    # Build context object
    context = {
        "msc_prompt": extract_last_user_message(msc_dict),
        "input": {
            "msc_dict": msc_dict,
            "strategy": infer_strategy(msc_dict),
            "order_datetime": timestamp_to_iso(msc_dict[0]["ts_ms"]) if msc_dict else None
        },
        "note": f"Reward model sample - {info.get('source', 'unknown')}",
        "tags": ["reward_sample", info.get("source", "unknown")],
        "meta": {
            "source": info.get("source", "unknown"),
            "created_at": int(msc_dict[0]["ts_ms"] / 1000) if msc_dict else int(time.time()),
            "origin_msg_id": info.get("origin_msg_id"),
            "order_id": info.get("order_id")
        }
    }

    return context


def main():
    # File paths
    input_file = Path(__file__).parent.parent / "reward_samples.eval.merged.with_reason.jsonl"
    output_file = Path(__file__).parent.parent / "reward_contexts.json"

    print(f"Reading from: {input_file}")

    # Read JSONL and convert
    contexts = []
    with open(input_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                record = json.loads(line.strip())
                context = convert_record(record)
                contexts.append(context)
            except json.JSONDecodeError as e:
                print(f"Warning: Skipping line {line_num} due to JSON error: {e}")
            except Exception as e:
                print(f"Warning: Error processing line {line_num}: {e}")

    # Write output
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(contexts, f, ensure_ascii=False, indent=2)

    print(f"✓ Converted {len(contexts)} records")
    print(f"✓ Output saved to: {output_file}")


if __name__ == "__main__":
    main()
