from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import click
from pytools.tools import cprint
from rich.console import Console
from rich.table import Table


def percentile(values: list[float], p: int) -> float | None:
    if not values:
        return None
    ordered_values = sorted(values)
    if len(ordered_values) == 1:
        return ordered_values[0]
    rank = (len(ordered_values) - 1) * (p / 100)
    lower_index = math.floor(rank)
    upper_index = math.ceil(rank)
    lower_value = ordered_values[lower_index]
    upper_value = ordered_values[upper_index]
    if lower_index == upper_index:
        return lower_value
    weight = rank - lower_index
    return lower_value + (upper_value - lower_value) * weight


def build_summary(values: list[int | float]) -> dict[str, float | int | None]:
    if not values:
        return {"avg": None, "p20": None, "p50": None, "p70": None, "p90": None, "p99": None}
    numeric_values = [float(value) for value in values]
    return {
        "avg": round(sum(numeric_values) / len(numeric_values), 2),
        "p20": round(percentile(numeric_values, 20), 2) if percentile(numeric_values, 20) is not None else None,
        "p50": round(percentile(numeric_values, 50), 2) if percentile(numeric_values, 50) is not None else None,
        "p70": round(percentile(numeric_values, 70), 2) if percentile(numeric_values, 70) is not None else None,
        "p90": round(percentile(numeric_values, 90), 2) if percentile(numeric_values, 90) is not None else None,
        "p99": round(percentile(numeric_values, 99), 2) if percentile(numeric_values, 99) is not None else None,
    }


def build_metrics_table(rows: list[tuple[str, dict[str, float | int | None]]]) -> Table:
    table = Table(show_header=True, box=None, pad_edge=False, padding=(0, 1), expand=False)
    table.add_column("指标", header_style="bold green", style="green", no_wrap=True)
    table.add_column("avg", header_style="bold green", style="green", justify="right", no_wrap=True)
    table.add_column("p20", header_style="bold green", style="green", justify="right", no_wrap=True)
    table.add_column("p50", header_style="bold green", style="green", justify="right", no_wrap=True)
    table.add_column("p70", header_style="bold green", style="green", justify="right", no_wrap=True)
    table.add_column("p90", header_style="bold green", style="green", justify="right", no_wrap=True)
    table.add_column("p99", header_style="bold green", style="green", justify="right", no_wrap=True)
    for metric_label, summary in rows:
        table.add_row(
            metric_label,
            str(summary["avg"]),
            str(summary["p20"]),
            str(summary["p50"]),
            str(summary["p70"]),
            str(summary["p90"]),
            str(summary["p99"]),
        )
    return table


@click.command()
@click.option("--path", default="data/hibae_chat_records.jsonl", show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--max-size", type=int, default=None, help="最多读取多少行 jsonl。")
def main(path: Path, max_size: int | None) -> None:
    pair_stats: dict[tuple[str, str], dict[str, Any]] = {}
    total_messages = 0

    rows_read = 0
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if max_size is not None and rows_read >= max_size:
                break
            stripped_line = line.strip()
            if not stripped_line:
                continue
            row = json.loads(stripped_line)
            rows_read += 1

            info = row.get("info", {})
            user_id = str(info.get("user_id", "")).strip()
            bot_id = str(info.get("bot_name", "")).strip()
            if not user_id or not bot_id:
                continue

            key = (user_id, bot_id)
            stats = pair_stats.setdefault(
                key,
                {
                    "user_message_count": 0,
                    "user_text_length": 0,
                    "bot_message_count": 0,
                    "bot_text_length": 0,
                },
            )

            conversation = row.get("conversation", [])
            if not isinstance(conversation, list):
                continue
            for message in conversation:
                if not isinstance(message, dict):
                    continue
                text = str(message.get("text", "")).strip()
                if not text:
                    continue
                total_messages += 1
                is_user = bool(message.get("from_user"))
                if is_user:
                    stats["user_message_count"] += 1
                    stats["user_text_length"] += len(text)
                else:
                    stats["bot_message_count"] += 1
                    stats["bot_text_length"] += len(text)

    per_pair_user_message_counts: list[int] = []
    per_pair_user_text_lengths: list[int] = []
    per_pair_user_avg_message_lengths: list[float] = []
    per_pair_bot_message_counts: list[int] = []
    per_pair_bot_text_lengths: list[int] = []
    per_pair_bot_avg_message_lengths: list[float] = []

    for stats in pair_stats.values():
        per_pair_user_message_counts.append(int(stats["user_message_count"]))
        per_pair_user_text_lengths.append(int(stats["user_text_length"]))
        per_pair_bot_message_counts.append(int(stats["bot_message_count"]))
        per_pair_bot_text_lengths.append(int(stats["bot_text_length"]))

        user_message_count = int(stats["user_message_count"])
        if user_message_count > 0:
            per_pair_user_avg_message_lengths.append(float(stats["user_text_length"]) / user_message_count)

        bot_message_count = int(stats["bot_message_count"])
        if bot_message_count > 0:
            per_pair_bot_avg_message_lengths.append(float(stats["bot_text_length"]) / bot_message_count)

    cprint(f"path: {path.as_posix()}", style="cyan")
    cprint(f"rows_read: {rows_read}", style="cyan")
    cprint(f"user_bot_pair_count: {len(pair_stats)}", style="cyan")
    cprint(f"total_messages: {total_messages}", style="cyan")

    console = Console(width=120)
    metrics_table = build_metrics_table(
        [
            ("用户聊天次数", build_summary(per_pair_user_message_counts)),
            ("用户聊天内容总长度", build_summary(per_pair_user_text_lengths)),
            ("用户单轮平均长度", build_summary(per_pair_user_avg_message_lengths)),
            ("顾问聊天次数", build_summary(per_pair_bot_message_counts)),
            ("顾问聊天内容总长度", build_summary(per_pair_bot_text_lengths)),
            ("顾问单轮平均长度", build_summary(per_pair_bot_avg_message_lengths)),
        ]
    )
    console.print(metrics_table)


if __name__ == "__main__":
    main()
