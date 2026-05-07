#!/usr/bin/env python3
"""
chunk_transcript.py — Chunk a MemPalace transcript file and generate metadata.

Input:  scripts/output/chaiting-transcript.txt
        MemPalace > marker format. Conversations are separated by double blank
        lines (\\n\\n\\n). Each conversation contains exchange pairs:
            > [user turn]
            [bot response]

Output: scripts/output/chaiting-chunks.jsonl
        One JSON object per line, each representing one Drawer:
        {
            "chunk_id":      str   — sha256(source + convo_index + chunk_index)[:24]
            "convo_index":   int   — which conversation (0-based)
            "chunk_index":   int   — position within conversation (0-based)
            "global_index":  int   — position across all conversations (0-based)
            "source_file":   str   — input file name
            "text":          str   — full chunk text (user turn + bot response)
            "user_turn":     str   — user message without the leading "> "
            "bot_response":  str   — bot reply (may be empty for orphan user turns)
            "char_count":    int   — len(text)
            "room":          str   — topic: technical/architecture/planning/decisions/problems/general
        }

Usage:
    python scripts/chunk_transcript.py [input_path] [output_path]
"""

import hashlib
import json
import re
import sys
from pathlib import Path


DEFAULT_INPUT = Path(__file__).parent / "output" / "chaiting-transcript.txt"
DEFAULT_OUTPUT = Path(__file__).parent / "output" / "chaiting-chunks.jsonl"

CHUNK_SIZE = 800       # max chars per drawer, mirrors convo_miner.py
MIN_CHUNK_SIZE = 30    # discard chunks shorter than this

# ── Room detection ────────────────────────────────────────────────────────────
TOPIC_KEYWORDS = {
    "technical": [
        "code", "python", "function", "bug", "error", "api", "database",
        "server", "deploy", "git", "test", "debug", "refactor",
    ],
    "architecture": [
        "architecture", "design", "pattern", "structure", "schema",
        "interface", "module", "component", "service", "layer",
    ],
    "planning": [
        "plan", "roadmap", "milestone", "deadline", "priority",
        "sprint", "backlog", "scope", "requirement", "spec",
    ],
    "decisions": [
        "decided", "chose", "picked", "switched", "migrated",
        "replaced", "trade-off", "alternative", "option", "approach",
    ],
    "problems": [
        "problem", "issue", "broken", "failed", "crash",
        "stuck", "workaround", "fix", "solved", "resolved",
    ],
}


def detect_room(text: str) -> str:
    text_lower = text[:3000].lower()
    scores = {
        room: sum(1 for kw in keywords if kw in text_lower)
        for room, keywords in TOPIC_KEYWORDS.items()
    }
    scores = {r: s for r, s in scores.items() if s > 0}
    return max(scores, key=scores.get) if scores else "general"


# ── Chunking ──────────────────────────────────────────────────────────────────

def split_conversations(content: str) -> list:
    """Split on double blank lines (\\n\\n\\n) — conversation boundaries."""
    return [c.strip() for c in re.split(r"\n{3,}", content) if c.strip()]


def chunk_conversation(convo_text: str, convo_index: int, global_offset: int, source_file: str) -> list:
    """Split one conversation into Drawers by > markers.

    Each > line starts a new Drawer. The bot response is everything until
    the next > line. Chunks exceeding CHUNK_SIZE are split into continuation
    Drawers.

    Returns list of chunk dicts.
    """
    lines = convo_text.split("\n")
    chunks = []
    i = 0

    while i < len(lines):
        line = lines[i]
        if not line.strip().startswith(">"):
            i += 1
            continue

        user_turn = line.strip()
        i += 1

        # Collect bot response lines until next > or end
        bot_lines = []
        while i < len(lines):
            next_line = lines[i]
            if next_line.strip().startswith(">") or next_line.strip().startswith("---"):
                break
            if next_line.strip():
                bot_lines.append(next_line.strip())
            i += 1

        bot_response = "\n".join(bot_lines)
        full_text = f"{user_turn}\n{bot_response}".strip() if bot_response else user_turn

        # Split into CHUNK_SIZE-sized Drawers if needed
        segments = _split_by_size(full_text)

        for seg in segments:
            if len(seg.strip()) < MIN_CHUNK_SIZE:
                continue
            chunk_index = len(chunks)
            global_index = global_offset + chunk_index
            chunk_id = _make_id(source_file, convo_index, chunk_index)

            # Extract user_turn and bot_response from the segment
            seg_lines = seg.split("\n", 1)
            seg_user = seg_lines[0].lstrip("> ").strip() if seg_lines[0].startswith(">") else ""
            seg_bot = seg_lines[1].strip() if len(seg_lines) > 1 else ""

            chunks.append({
                "chunk_id": chunk_id,
                "convo_index": convo_index,
                "chunk_index": chunk_index,
                "global_index": global_index,
                "source_file": source_file,
                "text": seg,
                "user_turn": seg_user,
                "bot_response": seg_bot,
                "char_count": len(seg),
                "room": detect_room(seg),
            })

    return chunks


def _split_by_size(text: str) -> list:
    """Split text into CHUNK_SIZE-char segments, preserving the > header on the first."""
    if len(text) <= CHUNK_SIZE:
        return [text]

    segments = []
    first = text[:CHUNK_SIZE]
    segments.append(first)
    remainder = text[CHUNK_SIZE:]
    while remainder:
        segments.append(remainder[:CHUNK_SIZE])
        remainder = remainder[CHUNK_SIZE:]
    return segments


def _make_id(source_file: str, convo_index: int, chunk_index: int) -> str:
    key = f"{source_file}|{convo_index}|{chunk_index}"
    return hashlib.sha256(key.encode()).hexdigest()[:24]


# ── Main ──────────────────────────────────────────────────────────────────────

def chunk_transcript(input_path: Path, output_path: Path) -> None:
    print(f"Input:  {input_path}")
    print(f"Output: {output_path}")

    with open(input_path, "r", encoding="utf-8") as f:
        content = f.read()

    print(f"File size: {len(content):,} chars")

    conversations = split_conversations(content)
    print(f"Conversations: {len(conversations)}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    source_file = input_path.name
    total_chunks = 0
    room_counts: dict = {}

    with open(output_path, "w", encoding="utf-8") as out:
        for convo_index, convo_text in enumerate(conversations):
            chunks = chunk_conversation(convo_text, convo_index, total_chunks, source_file)
            for chunk in chunks:
                out.write(json.dumps(chunk, ensure_ascii=False) + "\n")
                room_counts[chunk["room"]] = room_counts.get(chunk["room"], 0) + 1
            total_chunks += len(chunks)

            if (convo_index + 1) % 100 == 0:
                print(f"  Processed {convo_index + 1}/{len(conversations)} conversations "
                      f"({total_chunks:,} chunks so far)...")

    print(f"\nTotal chunks: {total_chunks:,}")
    print("\nBy room:")
    for room, count in sorted(room_counts.items(), key=lambda x: x[1], reverse=True):
        pct = count / total_chunks * 100
        print(f"  {room:15} {count:7,}  ({pct:.1f}%)")

    # Preview first 2 chunks
    print("\n--- Preview (first 2 chunks) ---")
    with open(output_path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i >= 2:
                break
            chunk = json.loads(line)
            print(f"\nchunk_id:     {chunk['chunk_id']}")
            print(f"convo_index:  {chunk['convo_index']}")
            print(f"chunk_index:  {chunk['chunk_index']}")
            print(f"global_index: {chunk['global_index']}")
            print(f"room:         {chunk['room']}")
            print(f"char_count:   {chunk['char_count']}")
            print(f"user_turn:    {chunk['user_turn'][:80]}")
            print(f"bot_response: {chunk['bot_response'][:80]}")
            print(f"text preview: {chunk['text'][:120]}")

    print(f"\nSaved to: {output_path}")


if __name__ == "__main__":
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUTPUT
    chunk_transcript(input_path, output_path)
