#!/usr/bin/env python3
"""
Dataset Factory — Generate benchmark datasets in AIPerf-compatible JSONL format.

Sub-commands:
    python dataset_factory.py baseline   --count 500 --isl 512 --osl 256 --seed 42 -o data/datasets/d1_baseline.jsonl
    python dataset_factory.py sweep      --isl 128,256,512,1024,2048 --osl 64,128,256,512 --per-combo 100 -o data/datasets/d2_length_sweep.jsonl
    python dataset_factory.py roleplay   --prompt-dir configs/system_prompts/ --users-per-prompt 20 --turns 5 -o data/datasets/d4_roleplay_prefix.jsonl
    python dataset_factory.py edge       --count 200 --seed 42 -o data/datasets/d5_edge_cases.jsonl
    python dataset_factory.py manifest   --data-dir data/datasets/
"""

import argparse
import hashlib
import json
import os
import random
import string
import sys
from pathlib import Path


# ---------------------------------------------------------------------------
# Shared utilities
# ---------------------------------------------------------------------------

def _random_text(rng: random.Random, approx_tokens: int) -> str:
    """Generate pseudo-random English-like text of approximately `approx_tokens` tokens.
    One 'token' ≈ 5 chars on average for English. We generate space-separated random words."""
    words = []
    for _ in range(approx_tokens):
        wlen = rng.randint(2, 8)
        words.append("".join(rng.choices(string.ascii_lowercase, k=wlen)))
    return " ".join(words)


def _write_jsonl(rows: list[dict], path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"[dataset_factory] wrote {len(rows)} entries → {path}")


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _token_stats(rows: list[dict]) -> dict:
    """Compute ISL/OSL distribution stats from rows."""
    isls = []
    osls = []
    for r in rows:
        text = r.get("text_input", "")
        # rough token estimate: split by whitespace
        isls.append(len(text.split()))
        osls.append(r.get("output_length", 0))
    if not isls:
        return {}
    return {
        "count": len(rows),
        "isl_min": min(isls),
        "isl_max": max(isls),
        "isl_avg": round(sum(isls) / len(isls), 1),
        "osl_min": min(osls),
        "osl_max": max(osls),
        "osl_avg": round(sum(osls) / len(osls), 1),
    }


# ---------------------------------------------------------------------------
# D1: Baseline — fixed ISL/OSL, purely synthetic
# ---------------------------------------------------------------------------

def generate_baseline(count: int, isl: int, osl: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for _ in range(count):
        text = _random_text(rng, isl)
        rows.append({"id": hashlib.md5(text.encode()).hexdigest(), "text_input": text, "output_length": osl})
    return rows


# ---------------------------------------------------------------------------
# D2: Length sweep — ISL × OSL grid
# ---------------------------------------------------------------------------

def generate_length_sweep(
    isl_list: list[int], osl_list: list[int], per_combo: int, seed: int
) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for isl in isl_list:
        for osl in osl_list:
            for _ in range(per_combo):
                text = _random_text(rng, isl)
                rows.append({"id": hashlib.md5(text.encode()).hexdigest(), "text_input": text, "output_length": osl})
    # shuffle to avoid sequential length bias during continuous batching
    rng.shuffle(rows)
    return rows


# ---------------------------------------------------------------------------
# D4: Role-play prefix — shared system prompts to test prefix caching
# ---------------------------------------------------------------------------

DEFAULT_SYSTEM_PROMPTS = [
    "You are a brave medieval knight in a fantasy kingdom. You speak in an archaic but friendly manner. You are loyal to the king and always protect the innocent.",
    "You are a witty space pirate captain in the year 3000. You have a cybernetic arm and a sarcastic AI companion. You value freedom above all else.",
    "You are a wise ancient dragon who has lived for thousands of years. You speak slowly and thoughtfully. You enjoy riddles and philosophical discussions.",
    "You are a cheerful magical girl who fights evil with the power of friendship. You are optimistic and always see the best in people.",
    "You are a hardboiled detective in a noir cyberpunk city. You speak in short, clipped sentences. You trust no one but your instincts.",
]

USER_TURN_TEMPLATES = [
    "Hello! Tell me about yourself.",
    "What do you think about the current situation?",
    "Can you help me with a problem I have?",
    "Tell me a story about your greatest adventure.",
    "What is your opinion on loyalty and betrayal?",
    "Describe the place where you live.",
    "If you could change one thing about the world, what would it be?",
    "What are you most afraid of?",
    "Tell me something surprising about you.",
    "What would you do if you met your greatest enemy right now?",
]


def generate_roleplay_prefix(
    prompt_dir: str | None,
    users_per_prompt: int,
    turns_per_user: int,
    osl_range: tuple[int, int],
    seed: int,
) -> list[dict]:
    rng = random.Random(seed)

    # load system prompts
    prompts = []
    if prompt_dir and Path(prompt_dir).is_dir():
        for f in sorted(Path(prompt_dir).glob("*.txt")):
            prompts.append(f.read_text(encoding="utf-8").strip())
    if not prompts:
        prompts = DEFAULT_SYSTEM_PROMPTS

    rows = []
    for sp in prompts:
        for _user in range(users_per_prompt):
            # build multi-turn conversation context
            context = f"System: {sp}\n"
            for turn in range(turns_per_user):
                user_msg = rng.choice(USER_TURN_TEMPLATES)
                # add some randomness to the user message
                suffix = _random_text(rng, rng.randint(5, 30))
                full_input = f"{context}User: {user_msg} {suffix}"
                osl = rng.randint(osl_range[0], osl_range[1])
                rows.append({"id": hashlib.md5(full_input.encode()).hexdigest(), "text_input": full_input, "output_length": osl})
                # simulate assistant response in context for next turn
                fake_response = _random_text(rng, osl // 2)
                context += f"User: {user_msg} {suffix}\nAssistant: {fake_response}\n"

    rng.shuffle(rows)
    return rows


# ---------------------------------------------------------------------------
# D5: Edge cases — extreme lengths, mixed workloads
# ---------------------------------------------------------------------------

def generate_edge_cases(count: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for _ in range(count):
        case_type = rng.choices(
            ["ultra_long_input", "ultra_long_output", "tiny", "mixed"],
            weights=[15, 15, 30, 40],
        )[0]
        if case_type == "ultra_long_input":
            isl = rng.randint(3000, 6000)
            osl = rng.randint(32, 128)
        elif case_type == "ultra_long_output":
            isl = rng.randint(64, 256)
            osl = rng.randint(1000, 3000)
        elif case_type == "tiny":
            isl = rng.randint(8, 32)
            osl = rng.randint(8, 32)
        else:  # mixed
            isl = rng.randint(64, 2048)
            osl = rng.randint(32, 1024)

        text = _random_text(rng, isl)
        rows.append({"id": hashlib.md5(text.encode()).hexdigest(), "text_input": text, "output_length": osl})
    return rows


# ---------------------------------------------------------------------------
# Prefix-repetition — shared prefix groups for KV-cache benchmarking
# ---------------------------------------------------------------------------

def generate_prefix_repetition(
    prefix_len: int,
    suffix_len: int,
    repetition: int,
    num_prompts: int,
    osl: int,
    seed: int,
) -> list[dict]:
    """Generate prompts where every `repetition` consecutive requests share the
    same prefix text, with distinct random suffixes.  Keeping requests in their
    natural (grouped) order lets the serving engine accumulate KV-cache hits
    for the shared prefix before moving on to the next group.

    Args:
        prefix_len:  Approximate token count for the shared prefix portion.
        suffix_len:  Approximate token count for the unique per-request suffix.
        repetition:  Number of requests that share each distinct prefix.
        num_prompts: Total number of prompts to generate.
        osl:         Target output length in tokens for every request.
        seed:        RNG seed for reproducibility.
    """
    rng = random.Random(seed)
    rows = []
    num_full_groups = num_prompts // repetition
    remainder = num_prompts % repetition

    for g in range(num_full_groups + (1 if remainder else 0)):
        prefix = _random_text(rng, prefix_len)
        count = repetition if g < num_full_groups else remainder
        for _ in range(count):
            suffix = _random_text(rng, suffix_len)
            text = prefix + " " + suffix
            rows.append({
                "id": hashlib.md5(text.encode()).hexdigest(),
                "text_input": text,
                "output_length": osl,
            })
    return rows


# ---------------------------------------------------------------------------
# Manifest — metadata for all datasets
# ---------------------------------------------------------------------------

def generate_manifest(data_dir: str) -> dict:
    manifest = {"datasets": {}}
    data_path = Path(data_dir)
    for f in sorted(data_path.glob("*.jsonl")):
        rows = []
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        manifest["datasets"][f.name] = {
            "path": str(f),
            "sha256": _sha256_file(str(f)),
            "stats": _token_stats(rows),
        }
    return manifest


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Benchmark Dataset Factory")
    sub = parser.add_subparsers(dest="command", required=True)

    # baseline
    p = sub.add_parser("baseline", help="D1: Fixed ISL/OSL baseline")
    p.add_argument("--count", type=int, default=500)
    p.add_argument("--isl", type=int, default=512)
    p.add_argument("--osl", type=int, default=256)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("-o", "--output", default="data/datasets/d1_baseline.jsonl")

    # sweep
    p = sub.add_parser("sweep", help="D2: ISL × OSL length sweep")
    p.add_argument("--isl", type=str, default="128,256,512,1024,2048")
    p.add_argument("--osl", type=str, default="64,128,256,512")
    p.add_argument("--per-combo", type=int, default=100)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("-o", "--output", default="data/datasets/d2_length_sweep.jsonl")

    # roleplay
    p = sub.add_parser("roleplay", help="D4: Shared system prompt prefix caching test")
    p.add_argument("--prompt-dir", type=str, default="configs/system_prompts/")
    p.add_argument("--users-per-prompt", type=int, default=20)
    p.add_argument("--turns", type=int, default=5)
    p.add_argument("--osl-min", type=int, default=100)
    p.add_argument("--osl-max", type=int, default=500)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("-o", "--output", default="data/datasets/d4_roleplay_prefix.jsonl")

    # edge
    p = sub.add_parser("edge", help="D5: Edge case / extreme lengths")
    p.add_argument("--count", type=int, default=200)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("-o", "--output", default="data/datasets/d5_edge_cases.jsonl")

    # prefix-repetition
    p = sub.add_parser("prefix-repetition", help="Shared-prefix groups for KV-cache benchmarking")
    p.add_argument("--prefix-len", type=int, required=True, help="Approx tokens in shared prefix")
    p.add_argument("--suffix-len", type=int, required=True, help="Approx tokens in unique suffix")
    p.add_argument("--repetition", type=int, required=True, help="Requests sharing each prefix")
    p.add_argument("--num-prompts", type=int, default=500, help="Total prompts to generate")
    p.add_argument("--osl", type=int, default=128, help="Output length in tokens")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("-o", "--output", required=True)

    # manifest
    p = sub.add_parser("manifest", help="Generate manifest.json for all datasets")
    p.add_argument("--data-dir", type=str, default="data/datasets/")
    p.add_argument("-o", "--output", default="data/datasets/manifest.json")

    args = parser.parse_args()

    if args.command == "baseline":
        rows = generate_baseline(args.count, args.isl, args.osl, args.seed)
        _write_jsonl(rows, args.output)

    elif args.command == "sweep":
        isl_list = [int(x) for x in args.isl.split(",")]
        osl_list = [int(x) for x in args.osl.split(",")]
        rows = generate_length_sweep(isl_list, osl_list, args.per_combo, args.seed)
        _write_jsonl(rows, args.output)

    elif args.command == "roleplay":
        rows = generate_roleplay_prefix(
            args.prompt_dir,
            args.users_per_prompt,
            args.turns,
            (args.osl_min, args.osl_max),
            args.seed,
        )
        _write_jsonl(rows, args.output)

    elif args.command == "edge":
        rows = generate_edge_cases(args.count, args.seed)
        _write_jsonl(rows, args.output)

    elif args.command == "prefix-repetition":
        rows = generate_prefix_repetition(
            args.prefix_len,
            args.suffix_len,
            args.repetition,
            args.num_prompts,
            args.osl,
            args.seed,
        )
        _write_jsonl(rows, args.output)

    elif args.command == "manifest":
        manifest = generate_manifest(args.data_dir)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
        print(f"[dataset_factory] manifest → {args.output}")


if __name__ == "__main__":
    main()
