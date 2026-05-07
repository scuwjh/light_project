#!/usr/bin/env python3
"""
Log Converter — Convert production roleplay JSONL logs to AIPerf benchmark format.

Supports:
  1. Roleplay JSONL (conversations + chosen/rejected format from RM training data)
  2. Generic chat logs (OpenAI-style messages array)
  3. Raw text logs (one prompt per line)

Usage:
    # Roleplay JSONL (your production format)
    python log_converter.py roleplay --input data/logs/production.jsonl -o data/datasets/d3_production.jsonl

    # With timestamp replay (from access logs)
    python log_converter.py roleplay --input data/logs/production.jsonl --timestamps data/logs/access_timestamps.txt -o data/datasets/d3_replay.jsonl

    # Generic OpenAI chat format
    python log_converter.py generic --input data/logs/chat_logs.jsonl -o data/datasets/d3_generic.jsonl

    # Analyze log distribution without converting
    python log_converter.py analyze --input data/logs/production.jsonl
"""

import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Chat templates (matching your test_flip_rm_api.py)
# ---------------------------------------------------------------------------

CHAT_TEMPLATES = {
    "chatml": {
        "system": "<|im_start|>system\n{content}<|im_end|>",
        "user": "<|im_start|>user\n{content}<|im_end|>",
        "assistant": "<|im_start|>assistant\n{content}<|im_end|>",
        "gen_prompt": "<|im_start|>assistant\n",
    },
    "llama3": {
        "system": "<|start_header_id|>system<|end_header_id|>\n\n{content}<|eot_id|>",
        "user": "<|start_header_id|>user<|end_header_id|>\n\n{content}<|eot_id|>",
        "assistant": "<|start_header_id|>assistant<|end_header_id|>\n\n{content}<|eot_id|>",
        "gen_prompt": "<|start_header_id|>assistant<|end_header_id|>\n\n",
    },
    "mistral": {
        "system": "",  # mistral has no system role in standard template
        "user": "[INST] {content} [/INST]",
        "assistant": "{content}</s> ",
        "gen_prompt": "",
    },
}


def apply_chat_template(conversations: list[dict], format_type: str = "chatml") -> str:
    """Apply chat template to conversation messages, matching build_prompt_completion logic."""
    tmpl = CHAT_TEMPLATES.get(format_type, CHAT_TEMPLATES["chatml"])
    parts = []

    # Build conversation context (exclude last assistant turn — that's the response to generate)
    msgs = list(conversations)
    if msgs and msgs[-1].get("role") == "assistant":
        msgs = msgs[:-1]

    for msg in msgs:
        role = msg.get("role", "user")
        content = msg.get("content", "").strip()
        if not content:
            continue
        if role in tmpl and tmpl[role]:
            parts.append(tmpl[role].format(content=content))
        else:
            # fallback
            parts.append(f"{role}: {content}")

    prompt = "\n".join(parts)
    # Add generation prompt
    if tmpl.get("gen_prompt"):
        prompt += "\n" + tmpl["gen_prompt"]

    return prompt


# ---------------------------------------------------------------------------
# Roleplay JSONL converter (your production format)
# ---------------------------------------------------------------------------

def convert_roleplay_jsonl(
    input_path: str,
    output_path: str,
    format_type: str = "chatml",
    max_samples: int | None = None,
    timestamps_path: str | None = None,
    use_chosen: bool = True,
    anonymize: bool = False,
    seed: int = 42,
    max_output_tokens: int = 512,
    replay_speed: float = 1.0,
) -> dict:
    """
    Convert roleplay JSONL to AIPerf format.

    Input format (per line):
    {
        "conversations": [{"role":"system","content":"..."}, {"role":"user","content":"..."}, ...],
        "chosen": {"role":"assistant","content":"..."},
        "rejected": {"role":"assistant","content":"..."},
        "format_type": "chatml",
        "bot_name": "...",
        "user_name": "...",
        ...
    }

    Output format (AIPerf mooncake_trace compatible):
    {"text_input": "<formatted prompt>", "output_length": <int>, "timestamp": <float>}
    """
    rng = random.Random(seed)

    # Load timestamps if provided (from access logs)
    timestamps = None
    if timestamps_path and Path(timestamps_path).exists():
        with open(timestamps_path) as f:
            timestamps = [float(line.strip()) for line in f if line.strip()]

    rows = []
    stats = {"total_lines": 0, "parsed": 0, "skipped": 0, "formats": {}, "token_lengths": []}

    with open(input_path, encoding="utf-8") as f:
        for line_num, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            stats["total_lines"] += 1

            if max_samples and len(rows) >= max_samples:
                break

            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                stats["skipped"] += 1
                continue

            # Extract conversations
            conversations = record.get("conversations", [])
            if not conversations:
                stats["skipped"] += 1
                continue

            # Determine format type
            fmt = record.get("format_type", format_type)
            stats["formats"][fmt] = stats["formats"].get(fmt, 0) + 1

            # Build prompt text
            prompt = apply_chat_template(conversations, fmt)

            # Estimate output length from chosen/rejected response
            response = record.get("chosen" if use_chosen else "rejected", {})
            response_text = response.get("content", "")
            # rough token estimate: ~4 chars per token for English, ~2 for CJK
            est_output_tokens = max(32, len(response_text) // 3)
            est_output_tokens = min(est_output_tokens, max_output_tokens)

            if anonymize:
                # hash the prompt to remove PII but preserve distribution
                prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()[:16]
                # replace user content with hash-seeded random text
                rng_anon = random.Random(prompt_hash)
                word_count = len(prompt.split())
                words = ["".join(rng_anon.choices("abcdefghijklmnopqrstuvwxyz", k=rng_anon.randint(2, 8))) for _ in range(word_count)]
                prompt = " ".join(words)

            row = {
                "text_input": prompt,
                "output_length": est_output_tokens,
            }

            # Stable unique id for cross-run correlation.
            # Prefer the source record's own id; fall back to md5 of the prompt.
            src_id = str(record.get("id") or "").strip()
            if not src_id:
                src_id = hashlib.md5(prompt.encode()).hexdigest()
            row["id"] = src_id

            # Add metadata for analysis (AIPerf ignores unknown fields)
            if record.get("bot_name"):
                row["_bot_name"] = record["bot_name"]

            # Add timestamp for replay mode
            if timestamps and line_num < len(timestamps):
                row["timestamp"] = round(timestamps[line_num] / replay_speed, 4)
            elif timestamps:
                # if we run out of timestamps, generate synthetic ones
                last_ts = rows[-1]["timestamp"] if rows else 0.0
                row["timestamp"] = round(last_ts + rng.expovariate(10) / replay_speed, 4)

            rows.append(row)
            stats["parsed"] += 1
            stats["token_lengths"].append(len(prompt.split()))

    # Write output
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # Compute stats
    if stats["token_lengths"]:
        lengths = stats["token_lengths"]
        stats["isl_min"] = min(lengths)
        stats["isl_max"] = max(lengths)
        stats["isl_avg"] = round(sum(lengths) / len(lengths), 1)
        stats["isl_p50"] = sorted(lengths)[len(lengths) // 2]
        stats["isl_p90"] = sorted(lengths)[int(len(lengths) * 0.9)]
    del stats["token_lengths"]

    print(f"[log_converter] {stats['parsed']}/{stats['total_lines']} records → {output_path}")
    return stats


# ---------------------------------------------------------------------------
# Generic chat log converter
# ---------------------------------------------------------------------------

def convert_generic_chat(
    input_path: str,
    output_path: str,
    max_samples: int | None = None,
    max_output_tokens: int = 512,
) -> dict:
    """
    Convert generic OpenAI-style chat logs.

    Input: JSONL with {"messages": [{"role":"...", "content":"..."}], ...}
    """
    rows = []
    stats = {"total_lines": 0, "parsed": 0, "skipped": 0}

    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            stats["total_lines"] += 1
            if max_samples and len(rows) >= max_samples:
                break

            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                stats["skipped"] += 1
                continue

            messages = record.get("messages") or record.get("conversations", [])
            if not messages:
                stats["skipped"] += 1
                continue

            # Use chatml format by default
            prompt = apply_chat_template(messages, "chatml")
            osl = record.get("max_tokens", record.get("output_length", max_output_tokens))

            row = {"text_input": prompt, "output_length": min(int(osl), max_output_tokens)}

            # Stable unique id — prefer source id, fall back to md5 of prompt
            src_id = str(record.get("id") or "").strip()
            if not src_id:
                src_id = hashlib.md5(prompt.encode()).hexdigest()
            row["id"] = src_id

            # preserve timestamp if present
            ts = record.get("timestamp")
            if ts is not None:
                row["timestamp"] = float(ts)

            rows.append(row)
            stats["parsed"] += 1

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"[log_converter] {stats['parsed']}/{stats['total_lines']} records → {output_path}")
    return stats


# ---------------------------------------------------------------------------
# Analyze log distribution
# ---------------------------------------------------------------------------

def analyze_log(input_path: str):
    """Print distribution statistics of a roleplay JSONL log."""
    lengths = []
    response_lengths = []
    formats = {}
    bots = {}

    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue

            convs = record.get("conversations", [])
            fmt = record.get("format_type", "unknown")
            bot = record.get("bot_name", "unknown")
            formats[fmt] = formats.get(fmt, 0) + 1
            bots[bot] = bots.get(bot, 0) + 1

            prompt = apply_chat_template(convs, fmt)
            lengths.append(len(prompt.split()))

            chosen = record.get("chosen", {})
            if chosen.get("content"):
                response_lengths.append(len(chosen["content"].split()))

    if not lengths:
        print("[analyze] No valid records found.")
        return

    lengths.sort()
    response_lengths.sort()
    n = len(lengths)

    print(f"\n{'='*50}")
    print(f"Log Analysis: {input_path}")
    print(f"{'='*50}")
    print(f"Total records: {n}")
    print(f"\nFormat types: {json.dumps(formats, indent=2)}")
    print(f"\nTop bots: {json.dumps(dict(sorted(bots.items(), key=lambda x:-x[1])[:10]), indent=2)}")
    print(f"\nInput length (approx tokens):")
    print(f"  min={lengths[0]}  p25={lengths[n//4]}  p50={lengths[n//2]}  p75={lengths[3*n//4]}  p90={lengths[int(n*0.9)]}  p99={lengths[int(n*0.99)]}  max={lengths[-1]}")
    print(f"  avg={sum(lengths)/n:.1f}")
    if response_lengths:
        rn = len(response_lengths)
        print(f"\nOutput length (approx tokens):")
        print(f"  min={response_lengths[0]}  p50={response_lengths[rn//2]}  p90={response_lengths[int(rn*0.9)]}  max={response_lengths[-1]}")
        print(f"  avg={sum(response_lengths)/rn:.1f}")
    print(f"{'='*50}\n")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Log Converter for LLM Benchmark")
    sub = parser.add_subparsers(dest="command", required=True)

    # roleplay
    p = sub.add_parser("roleplay", help="Convert roleplay JSONL (conversations + chosen/rejected)")
    p.add_argument("--input", "-i", required=True, help="Input JSONL path")
    p.add_argument("--output", "-o", default="data/datasets/d3_production_replay.jsonl")
    p.add_argument("--format", default="chatml", choices=["chatml", "llama3", "mistral"])
    p.add_argument("--max-samples", type=int, default=None)
    p.add_argument("--timestamps", type=str, default=None, help="File with one timestamp per line (for replay)")
    p.add_argument("--use-rejected", action="store_true", help="Use rejected response instead of chosen")
    p.add_argument("--anonymize", action="store_true", help="Hash-anonymize prompt content")
    p.add_argument("--max-output-tokens", type=int, default=72)
    p.add_argument("--replay-speed", type=float, default=1.0, help="Replay speed multiplier (>1 = faster)")
    p.add_argument("--seed", type=int, default=42)

    # generic
    p = sub.add_parser("generic", help="Convert generic OpenAI-style chat logs")
    p.add_argument("--input", "-i", required=True)
    p.add_argument("--output", "-o", default="data/datasets/d3_generic.jsonl")
    p.add_argument("--max-samples", type=int, default=None)
    p.add_argument("--max-output-tokens", type=int, default=72)

    # analyze
    p = sub.add_parser("analyze", help="Analyze log distribution statistics")
    p.add_argument("--input", "-i", required=True)

    args = parser.parse_args()

    if args.command == "roleplay":
        stats = convert_roleplay_jsonl(
            input_path=args.input,
            output_path=args.output,
            format_type=args.format,
            max_samples=args.max_samples,
            timestamps_path=args.timestamps,
            use_chosen=not args.use_rejected,
            anonymize=args.anonymize,
            seed=args.seed,
            max_output_tokens=args.max_output_tokens,
            replay_speed=args.replay_speed,
        )
        print(json.dumps(stats, indent=2))

    elif args.command == "generic":
        stats = convert_generic_chat(
            input_path=args.input,
            output_path=args.output,
            max_samples=args.max_samples,
            max_output_tokens=args.max_output_tokens,
        )
        print(json.dumps(stats, indent=2))

    elif args.command == "analyze":
        analyze_log(args.input)


if __name__ == "__main__":
    main()
