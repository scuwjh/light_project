#!/usr/bin/env python3
"""
convert_flip_jsonl.py — Convert chat JSONL files to MemPalace transcript format.

Supports two input shapes:
  - Single JSON object  (e.g. flip-1.jsonl)
  - True JSONL          (one conversation JSON object per line)

Each conversation object must have a "messages" list.
Each message has: {message_id, content, content_type, send_time, identify, gpt_type}

content_type handling:
    1  — plain text, content is a string
    4  — JSON string {sourceUrl, content, needPay, textMsg, ...} → extract inner "content"
    11 — JSON string {sourcePath, sourcePicture, content, ...}   → extract inner "content" (image description)
    3  — video/image media links only, no text → skip
    13 — empty string → skip
    15 — empty string → skip

Output: MemPalace > marker transcript format
    > [user message]
    [bot message]

Usage:
    python scripts/convert_flip_jsonl.py [input_path] [output_path]
"""

import json
import sys
from pathlib import Path


DEFAULT_INPUT = Path.home() / "flip-1.jsonl"
DEFAULT_OUTPUT = Path(__file__).parent / "output" / "flip-1-transcript.txt"

# content_types that carry no text (media links, empty)
_SKIP_CONTENT_TYPES = {3, 13, 15}

# content_types whose content field is a JSON string with an inner "content" key
_JSON_CONTENT_TYPES = {4, 11}


def extract_text(msg: dict) -> str:
    """Extract clean text from a message, handling all content_type variants.

    content_type=1  → plain text, return as-is
    content_type=4  → JSON string {sourceUrl, content, needPay, textMsg, ...}
                       extract inner "content" (bot voice message text)
    content_type=11 → JSON string {sourcePath, sourcePicture, content, ...}
                       extract inner "content" (AI-generated image description)
    content_type=3  → video/image media links, no usable text → skip
    content_type=13 → empty string → skip
    content_type=15 → empty string → skip
    """
    content_type = msg.get("content_type")
    raw = msg.get("content", "")

    if content_type in _SKIP_CONTENT_TYPES or not raw:
        return ""

    if content_type in _JSON_CONTENT_TYPES:
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
                return parsed.get("content", "").strip()
            except (json.JSONDecodeError, AttributeError):
                return raw.strip()
        if isinstance(raw, dict):
            return raw.get("content", "").strip()
        return ""

    # content_type=1 and any unknown types — treat as plain text
    return raw.strip() if isinstance(raw, str) else ""


def merge_consecutive(messages: list) -> list:
    """Merge consecutive messages from the same speaker into one turn.

    Prevents empty Drawers (user turn with no bot response) when a speaker
    sends several messages in a row before the other party replies.

    Returns list of (identify, text) tuples.
    """
    merged = []
    for msg in messages:
        text = extract_text(msg)
        if not text:
            continue
        identify = msg.get("identify", "")
        if merged and merged[-1][0] == identify:
            # Same speaker — append to the previous turn
            merged[-1] = (identify, merged[-1][1] + " " + text)
        else:
            merged.append((identify, text))
    return merged


def to_transcript(turns: list) -> str:
    """Convert (identify, text) pairs to MemPalace > marker format.

    user  → > text
    bot   → text  (followed by blank line)
    """
    lines = []
    for identify, text in turns:
        if identify == "user":
            lines.append(f"> {text}")
        else:
            lines.append(text)
            lines.append("")  # blank line after bot turn
    return "\n".join(lines)


def load_conversations(input_path: Path) -> list:
    """Load conversations from either a single JSON object or true JSONL.

    Returns a list of conversation dicts, each with a "messages" key.
    """
    with open(input_path, "r", encoding="utf-8") as f:
        first_char = f.read(1)
        f.seek(0)

        if first_char == "[":
            # JSON array of conversations
            return json.load(f)

        # Try true JSONL first (one conversation per line)
        lines = [l.strip() for l in f if l.strip()]

    if len(lines) == 1:
        # Single JSON object (e.g. flip-1.jsonl)
        data = json.loads(lines[0])
        return [data]

    convos = []
    parse_errors = 0
    for line in lines:
        try:
            convos.append(json.loads(line))
        except json.JSONDecodeError:
            parse_errors += 1
    if parse_errors:
        print(f"  Warning: {parse_errors} lines failed to parse, skipped.")
    return convos


def convert_conversation(convo: dict) -> tuple:
    """Convert a single conversation dict to transcript string.

    Returns (transcript_str, stats_dict).
    """
    messages = convo.get("messages", [])
    turns = merge_consecutive(messages)
    skipped = sum(1 for m in messages if not extract_text(m))
    transcript = to_transcript(turns)
    stats = {
        "total": len(messages),
        "skipped": skipped,
        "turns": len(turns),
        "user_turns": sum(1 for r, _ in turns if r == "user"),
        "bot_turns": sum(1 for r, _ in turns if r == "bot"),
        "drawers": sum(1 for line in transcript.splitlines() if line.startswith("> ")),
        "chars": len(transcript),
    }
    return transcript, stats


def convert(input_path: Path, output_path: Path) -> None:
    print(f"Input:  {input_path}")
    print(f"Output: {output_path}")

    convos = load_conversations(input_path)
    print(f"Conversations: {len(convos)}")

    transcripts = []
    total_stats = {k: 0 for k in ("total", "skipped", "turns", "user_turns", "bot_turns", "drawers", "chars")}

    for convo in convos:
        transcript, stats = convert_conversation(convo)
        if transcript.strip():
            transcripts.append(transcript)
        for k in total_stats:
            total_stats[k] += stats[k]

    combined = "\n\n".join(transcripts)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(combined)

    print(f"Total messages:    {total_stats['total']}")
    print(f"Skipped (no text): {total_stats['skipped']}")
    print(f"Turns after merge: {total_stats['turns']} "
          f"(user={total_stats['user_turns']}, bot={total_stats['bot_turns']})")
    print(f"Drawers (> marks): {total_stats['drawers']}")
    print(f"Output size:       {total_stats['chars']:,} chars")
    print(f"\nSaved to: {output_path}")

    print("\n--- Preview (first 10 lines) ---")
    for line in combined.splitlines()[:10]:
        print(line)


if __name__ == "__main__":
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUTPUT
    convert(input_path, output_path)
