from __future__ import annotations

import csv
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import click
from pytools.tools import console, cprint
from rich.console import Console
from rich.table import Table


DEFAULT_INPUT_PATH = Path("/data3/public/data/flipped/train_data/abtest_188_0224_latest14/chaiting-ab_485_2-8_2-18.jsonl")
DEFAULT_SWITCH_GAP_MINUTES = 30
DEFAULT_RETENTION_DAYS = 18
DEFAULT_TIMEZONE_OFFSET_HOURS = 8
DEFAULT_MIN_MATURE_DENOMINATOR = 100
DEFAULT_SESSION_RETENTION_THRESHOLDS = [5, 10, 30, 60]


@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx: click.Context) -> None:
    """AB 测试聊天数据分析工具。"""
    if ctx.invoked_subcommand is None:
        cprint(ctx.get_help(), style="cyan")


def extract_message_text(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        stripped_content = content.strip()
    else:
        stripped_content = str(content or "").strip()
    if not stripped_content or stripped_content == "customBreak":
        return ""
    if message.get("content_type") != 4:
        return stripped_content
    try:
        payload = json.loads(stripped_content)
    except json.JSONDecodeError:
        return stripped_content
    if isinstance(payload, dict):
        for key in ("content", "text"):
            value = payload.get(key)
            if value is None:
                continue
            nested_text = str(value).strip()
            if nested_text:
                return nested_text
    return stripped_content


def normalize_number(value: float | int | None) -> float | int | None:
    if value is None:
        return None
    rounded_value = round(float(value), 2)
    if math.isclose(rounded_value, round(rounded_value), abs_tol=1e-9):
        return int(round(rounded_value))
    return rounded_value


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
        return {
            "avg": None,
            "p20": None,
            "p50": None,
            "p70": None,
            "p90": None,
            "p99": None,
        }
    numeric_values = [float(value) for value in values]
    return {
        "avg": normalize_number(sum(numeric_values) / len(numeric_values)),
        "p20": normalize_number(percentile(numeric_values, 20)),
        "p50": normalize_number(percentile(numeric_values, 50)),
        "p70": normalize_number(percentile(numeric_values, 70)),
        "p90": normalize_number(percentile(numeric_values, 90)),
        "p99": normalize_number(percentile(numeric_values, 99)),
    }


def format_retention_rate(numerator: int, denominator: int, marker: str = "") -> str:
    if denominator <= 0:
        return ""
    if marker:
        return marker
    return f"{(numerator * 100 / denominator):.1f}%{marker}"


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


def build_retention_summary_table(
    summary_rows: list[dict[str, Any]],
    retention_days: int,
    count_column_label: str,
) -> Table:
    table = Table(show_header=True, box=None, pad_edge=False, padding=(0, 1), expand=False)
    table.add_column("分组", header_style="bold cyan", style="cyan", no_wrap=True)
    table.add_column(count_column_label, header_style="bold cyan", style="cyan", justify="right", no_wrap=True)
    for day in range(retention_days + 1):
        table.add_column(f"DAY {day}", header_style="bold cyan", style="cyan", justify="right", no_wrap=True)
    for summary in summary_rows:
        row = [summary["group_label"], str(summary["entity_count"])]
        row.extend(summary["retention_cells"])
        table.add_row(*row)
    return table


def build_cohort_table(group_label: str, cohort_rows: list[dict[str, Any]], retention_days: int) -> Table:
    table = Table(title=group_label, show_header=True, box=None, pad_edge=False, padding=(0, 1), expand=False)
    table.add_column("COHORT", header_style="bold magenta", style="magenta", no_wrap=True)
    table.add_column("SIZE", header_style="bold magenta", style="magenta", justify="right", no_wrap=True)
    for day in range(retention_days + 1):
        table.add_column(f"DAY {day}", header_style="bold magenta", style="magenta", justify="right", no_wrap=True)
    for cohort_row in cohort_rows:
        row = [cohort_row["cohort_date"], str(cohort_row["size"])]
        row.extend(cohort_row["retention_cells"])
        table.add_row(*row)
    return table


def parse_timezone(hours: int) -> timezone:
    return timezone(timedelta(hours=hours))


def to_local_date(ms: int, tz: timezone) -> date:
    return datetime.fromtimestamp(ms / 1000, tz=tz).date()


def build_cohort_retention_rows(
    active_dates_by_user: dict[str, set[date]],
    retention_days: int,
) -> tuple[list[dict[str, Any]], list[str], date | None]:
    if not active_dates_by_user:
        return [], [], None

    max_observed_date = max(max(active_dates) for active_dates in active_dates_by_user.values() if active_dates)
    cohorts: dict[date, dict[str, Any]] = {}

    for active_dates in active_dates_by_user.values():
        if not active_dates:
            continue
        first_active_date = min(active_dates)
        cohort = cohorts.setdefault(
            first_active_date,
            {
                "cohort_date": first_active_date,
                "size": 0,
                "retained_counts": [0] * (retention_days + 1),
            },
        )
        cohort["size"] += 1
        for day in range(retention_days + 1):
            if first_active_date + timedelta(days=day) in active_dates:
                cohort["retained_counts"][day] += 1

    cohort_rows: list[dict[str, Any]] = []
    for cohort_date in sorted(cohorts):
        cohort = cohorts[cohort_date]
        size = int(cohort["size"])
        retention_cells: list[str] = []
        for day in range(retention_days + 1):
            if cohort_date + timedelta(days=day) > max_observed_date:
                retention_cells.append("")
                continue
            retention_cells.append(format_retention_rate(int(cohort["retained_counts"][day]), size))
        cohort_rows.append(
            {
                "cohort_date": cohort_date.isoformat(),
                "size": size,
                "retention_cells": retention_cells,
                "retained_counts": cohort["retained_counts"],
            }
        )
    return cohort_rows, [cohort_date.isoformat() for cohort_date in sorted(cohorts)], max_observed_date


def build_group_retention_summary(
    group_label: str,
    cohort_rows: list[dict[str, Any]],
    max_observed_date: date | None,
    retention_days: int,
    min_mature_denominator: int,
) -> dict[str, Any]:
    if max_observed_date is None:
        return {
            "group_label": group_label,
            "entity_count": 0,
            "retention_cells": [""] * (retention_days + 1),
        }

    retention_cells: list[str] = []
    total_users = sum(int(row["size"]) for row in cohort_rows)
    for day in range(retention_days + 1):
        eligible_rows = [
            row
            for row in cohort_rows
            if date.fromisoformat(row["cohort_date"]) + timedelta(days=day) <= max_observed_date
        ]
        denominator = sum(int(row["size"]) for row in eligible_rows)
        numerator = sum(int(row["retained_counts"][day]) for row in eligible_rows)
        marker = "*" if 0 < denominator < min_mature_denominator else ""
        retention_cells.append(format_retention_rate(numerator, denominator, marker=marker))
    return {
        "group_label": group_label,
        "entity_count": total_users,
        "retention_cells": retention_cells,
    }


def build_table_console(retention_days: int) -> Console:
    return Console(width=max(160, 24 + (retention_days + 2) * 9))


def build_session_stats_summary(sessions: list[dict[str, Any]], thresholds: list[int]) -> dict[str, Any]:
    """汇总 session 留存、分布和分位指标。"""
    session_durations: list[float] = []
    session_message_counts: list[int] = []
    session_frequencies: list[float] = []
    retention_results: dict[int, list[bool]] = {threshold: [] for threshold in thresholds}

    for session in sessions:
        send_times = session["send_times"]
        retention = calculate_session_retention(send_times, thresholds)
        metrics = calculate_session_metrics(send_times)
        session["duration_minutes"] = metrics["duration_minutes"]
        session["message_count"] = metrics["message_count"]
        session["messages_per_minute"] = metrics["messages_per_minute"]
        for threshold in thresholds:
            session[f"retained_{threshold}m"] = retention[threshold]
            retention_results[threshold].append(retention[threshold])
        session_durations.append(float(metrics["duration_minutes"]))
        session_message_counts.append(int(metrics["message_count"]))
        session_frequencies.append(float(metrics["messages_per_minute"]))

    total_sessions = len(sessions)
    retention_rates = {
        threshold: {
            "retained_count": sum(retention_results[threshold]),
            "total_count": total_sessions,
            "retention_rate": (sum(retention_results[threshold]) / total_sessions) if total_sessions > 0 else 0.0,
        }
        for threshold in thresholds
    }

    duration_bins = [0, 1, 5, 10, 30, 60, 120, float("inf")]
    duration_labels = ["0-1m", "1-5m", "5-10m", "10-30m", "30-60m", "60-120m", "120m+"]
    message_bins = [1, 2, 6, 11, 21, 51, 101, float("inf")]
    message_labels = ["1", "2-5", "6-10", "11-20", "21-50", "51-100", "101+"]
    frequency_bins = [0, 0.5, 1, 2, 5, 10, float("inf")]
    frequency_labels = ["0-0.5", "0.5-1", "1-2", "2-5", "5-10", "10+"]

    return {
        "total_sessions": total_sessions,
        "session_retention": {
            f"{threshold}m": {
                "retained_count": retention_rates[threshold]["retained_count"],
                "total_count": retention_rates[threshold]["total_count"],
                "retention_rate": round(float(retention_rates[threshold]["retention_rate"]), 4),
                "retention_rate_percent": round(float(retention_rates[threshold]["retention_rate"]) * 100, 2),
            }
            for threshold in thresholds
        },
        "duration_distribution_minutes": build_distribution_summary(session_durations, duration_bins, duration_labels),
        "message_count_distribution": build_distribution_summary(
            [float(count) for count in session_message_counts],
            message_bins,
            message_labels,
        ),
        "frequency_distribution_per_minute": build_distribution_summary(
            session_frequencies,
            frequency_bins,
            frequency_labels,
        ),
        "session_metrics_summary": {
            "duration_minutes": build_summary(session_durations),
            "message_count": build_summary([float(count) for count in session_message_counts]),
            "messages_per_minute": build_summary(session_frequencies),
        },
        "session_avg_metrics": {
            "avg_session_duration_minutes": round(sum(session_durations) / len(session_durations), 2) if session_durations else 0.0,
            "avg_messages_per_session": round(sum(session_message_counts) / len(session_message_counts), 2) if session_message_counts else 0.0,
            "avg_messages_per_minute": round(sum(session_frequencies) / len(session_frequencies), 2) if session_frequencies else 0.0,
        },
    }


def iter_chat_rows(path: Path, max_size: int | None) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    rows_read = 0
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if max_size is not None and rows_read >= max_size:
                break
            stripped_line = line.strip()
            if not stripped_line:
                continue
            row = json.loads(stripped_line)
            rows.append(row)
            rows_read += 1
    return rows, rows_read


@cli.command("analyze")
@click.option("--path", default=DEFAULT_INPUT_PATH, show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--max-size", type=int, default=None, help="最多读取多少行 jsonl。")
@click.option(
    "--switch-gap-minutes",
    type=int,
    default=DEFAULT_SWITCH_GAP_MINUTES,
    show_default=True,
    help="相邻两条用户消息间隔超过多少分钟，记为一次聊天切换。",
)
@click.option(
    "--retention-days",
    type=int,
    default=DEFAULT_RETENTION_DAYS,
    show_default=True,
    help="cohort 留存表输出到多少天。",
)
@click.option(
    "--timezone-offset-hours",
    type=int,
    default=DEFAULT_TIMEZONE_OFFSET_HOURS,
    show_default=True,
    help="留存统计使用的时区偏移小时数。",
)
@click.option(
    "--show-cohort-table",
    is_flag=True,
    help="是否展示按 cohort 拆开的留存明细矩阵。",
)
@click.option(
    "--min-mature-denominator",
    type=int,
    default=DEFAULT_MIN_MATURE_DENOMINATOR,
    show_default=True,
    help="聚合留存成熟分母小于该值时，结果后追加特殊标记。",
)
def analyze(
    path: Path,
    max_size: int | None,
    switch_gap_minutes: int,
    retention_days: int,
    timezone_offset_hours: int,
    show_cohort_table: bool,
    min_mature_denominator: int,
) -> None:
    if max_size is not None and max_size <= 0:
        raise click.ClickException("--max-size 必须大于 0。")
    if switch_gap_minutes <= 0:
        raise click.ClickException("--switch-gap-minutes 必须大于 0。")
    if retention_days < 0:
        raise click.ClickException("--retention-days 不能小于 0。")
    if min_mature_denominator <= 0:
        raise click.ClickException("--min-mature-denominator 必须大于 0。")

    pair_stats: dict[tuple[str, str], dict[str, Any]] = {}
    bots_by_user: dict[str, set[str]] = {}
    user_active_dates: dict[str, set[date]] = {}
    conversation_active_dates: dict[str, set[date]] = {}
    group_user_active_dates: dict[str, dict[str, set[date]]] = {}
    group_conversation_active_dates: dict[str, dict[str, set[date]]] = {}
    total_messages = 0
    switch_gap_ms = switch_gap_minutes * 60 * 1000
    stats_timezone = parse_timezone(timezone_offset_hours)
    table_console = build_table_console(retention_days)

    rows, rows_read = iter_chat_rows(path, max_size)
    for row in rows:
        user_id = str(row.get("user_id", "")).strip()
        bot_id = str(row.get("bot_id", "")).strip()
        gpt_type = row.get("gpt_type")
        if not user_id or not bot_id:
            continue

        key = (user_id, bot_id)
        conversation_key = f"{user_id}|{bot_id}"
        group_label = f"gpt_type={gpt_type}"
        stats = pair_stats.setdefault(
            key,
            {
                "user_message_count": 0,
                "user_text_length": 0,
                "bot_message_count": 0,
                "bot_text_length": 0,
                "user_send_times": [],
                "active_dates": set(),
            },
        )
        bots_by_user.setdefault(user_id, set()).add(bot_id)
        user_active_dates.setdefault(user_id, set())
        conversation_active_dates.setdefault(conversation_key, set())
        group_user_active_dates.setdefault(group_label, {}).setdefault(user_id, set())
        group_conversation_active_dates.setdefault(group_label, {}).setdefault(conversation_key, set())

        messages = row.get("messages", [])
        if not isinstance(messages, list):
            continue
        for message in messages:
            if not isinstance(message, dict):
                continue
            identify = str(message.get("identify", "")).strip().lower()
            send_time = message.get("send_time")
            text = extract_message_text(message)
            total_messages += 1

            if identify == "user":
                stats["user_message_count"] += 1
                stats["user_text_length"] += len(text)
                if isinstance(send_time, (int, float)) and send_time > 0:
                    send_time_ms = int(send_time)
                    active_date = to_local_date(send_time_ms, stats_timezone)
                    stats["user_send_times"].append(send_time_ms)
                    stats["active_dates"].add(active_date)
                    user_active_dates[user_id].add(active_date)
                    conversation_active_dates[conversation_key].add(active_date)
                    group_user_active_dates[group_label][user_id].add(active_date)
                    group_conversation_active_dates[group_label][conversation_key].add(active_date)
            elif identify == "bot":
                stats["bot_message_count"] += 1
                stats["bot_text_length"] += len(text)

    per_pair_user_message_counts: list[int] = []
    per_pair_user_text_lengths: list[int] = []
    per_pair_user_avg_message_lengths: list[float] = []
    per_pair_bot_text_lengths: list[int] = []
    per_pair_bot_avg_message_lengths: list[float] = []
    per_pair_switch_counts: list[int] = []
    per_pair_active_day_counts: list[int] = []

    for stats in pair_stats.values():
        user_send_times = sorted(stats["user_send_times"])
        switch_count = 0
        for current_time, next_time in zip(user_send_times, user_send_times[1:]):
            if next_time - current_time > switch_gap_ms:
                switch_count += 1

        per_pair_user_message_counts.append(int(stats["user_message_count"]))
        per_pair_user_text_lengths.append(int(stats["user_text_length"]))
        per_pair_bot_text_lengths.append(int(stats["bot_text_length"]))
        per_pair_switch_counts.append(switch_count)
        per_pair_active_day_counts.append(len(stats["active_dates"]))

        user_message_count = int(stats["user_message_count"])
        if user_message_count > 0:
            per_pair_user_avg_message_lengths.append(float(stats["user_text_length"]) / user_message_count)

        bot_message_count = int(stats["bot_message_count"])
        if bot_message_count > 0:
            per_pair_bot_avg_message_lengths.append(float(stats["bot_text_length"]) / bot_message_count)

    distinct_bot_counts = [len(bot_ids) for bot_ids in bots_by_user.values()]

    cprint(f"path: {path.as_posix()}", style="cyan")
    cprint(f"rows_read: {rows_read}", style="cyan")
    cprint(f"user_bot_pair_count: {len(pair_stats)}", style="cyan")
    cprint(f"user_count: {len(bots_by_user)}", style="cyan")
    cprint(f"total_messages: {total_messages}", style="cyan")
    cprint(f"switch_gap_minutes: {switch_gap_minutes}", style="cyan")
    cprint(f"retention_days: {retention_days}", style="cyan")
    cprint(f"retention_timezone: UTC{timezone_offset_hours:+d}", style="cyan")
    cprint(f"show_cohort_table: {show_cohort_table}", style="cyan")
    cprint(f"min_mature_denominator: {min_mature_denominator}", style="cyan")
    cprint("note: 聊天切换次数按同一 user_id+bot_id 下相邻用户消息时间差计算。", style="yellow")
    cprint("note: 用户聊天天数按同一 user_id+bot_id 下出现过用户消息的自然日数计算。", style="yellow")
    cprint("note: 用户级 cohort 留存按 gpt_type 分组，并按 user_id 首次发送消息的自然日建 cohort。", style="yellow")
    cprint("note: conversation 级 cohort 留存按 gpt_type 分组，并按 user_id|bot_id 首次发送消息的自然日建 cohort。", style="yellow")
    cprint("note: 留存矩阵只统计至少出现过 1 条 user 消息的实体；未来尚未成熟的天数留空。", style="yellow")
    cprint("note: cohort 明细矩阵默认不展示，传 --show-cohort-table 时才输出。", style="yellow")
    cprint(f"note: 聚合留存显示 * 表示该日成熟分母小于 {min_mature_denominator}，波动较大，因此不展示具体百分比。", style="yellow")
    cprint("note: bot content_type=4 会优先解析其中嵌套的 content/text 字段；customBreak 不计入文本长度。", style="yellow")

    metrics_table = build_metrics_table(
        [
            ("用户聊天次数", build_summary(per_pair_user_message_counts)),
            ("用户聊天内容总长度", build_summary(per_pair_user_text_lengths)),
            ("用户单轮平均长度", build_summary(per_pair_user_avg_message_lengths)),
            ("机器人聊天内容总长度", build_summary(per_pair_bot_text_lengths)),
            ("机器人单轮平均长度", build_summary(per_pair_bot_avg_message_lengths)),
            ("聊天切换次数", build_summary(per_pair_switch_counts)),
            ("用户聊天天数", build_summary(per_pair_active_day_counts)),
            ("用户会聊的 bot 数", build_summary(distinct_bot_counts)),
        ]
    )
    table_console.print(metrics_table)

    user_retention_summary_rows: list[dict[str, Any]] = []
    overall_user_cohort_rows, _, overall_user_max_observed_date = build_cohort_retention_rows(
        {user_id: active_dates for user_id, active_dates in user_active_dates.items() if active_dates}, retention_days
    )
    user_retention_summary_rows.append(
        build_group_retention_summary(
            "overall",
            overall_user_cohort_rows,
            overall_user_max_observed_date,
            retention_days,
            min_mature_denominator,
        )
    )
    group_user_cohort_rows_by_label: dict[str, list[dict[str, Any]]] = {}
    for group_label in sorted(group_user_active_dates):
        cohort_rows, _, max_observed_date = build_cohort_retention_rows(
            {user_id: active_dates for user_id, active_dates in group_user_active_dates[group_label].items() if active_dates},
            retention_days,
        )
        group_user_cohort_rows_by_label[group_label] = cohort_rows
        user_retention_summary_rows.append(
            build_group_retention_summary(group_label, cohort_rows, max_observed_date, retention_days, min_mature_denominator)
        )
    table_console.print(build_retention_summary_table(user_retention_summary_rows, retention_days, "用户数"))

    conversation_retention_summary_rows: list[dict[str, Any]] = []
    overall_conversation_cohort_rows, _, overall_conversation_max_observed_date = build_cohort_retention_rows(
        {conversation_key: active_dates for conversation_key, active_dates in conversation_active_dates.items() if active_dates},
        retention_days,
    )
    conversation_retention_summary_rows.append(
        build_group_retention_summary(
            "overall",
            overall_conversation_cohort_rows,
            overall_conversation_max_observed_date,
            retention_days,
            min_mature_denominator,
        )
    )
    group_conversation_cohort_rows_by_label: dict[str, list[dict[str, Any]]] = {}
    for group_label in sorted(group_conversation_active_dates):
        cohort_rows, _, max_observed_date = build_cohort_retention_rows(
            {
                conversation_key: active_dates
                for conversation_key, active_dates in group_conversation_active_dates[group_label].items()
                if active_dates
            },
            retention_days,
        )
        group_conversation_cohort_rows_by_label[group_label] = cohort_rows
        conversation_retention_summary_rows.append(
            build_group_retention_summary(group_label, cohort_rows, max_observed_date, retention_days, min_mature_denominator)
        )
    table_console.print(build_retention_summary_table(conversation_retention_summary_rows, retention_days, "对话数"))

    if show_cohort_table:
        table_console.print(build_cohort_table("user_retention: overall", overall_user_cohort_rows, retention_days))
        for group_label in sorted(group_user_cohort_rows_by_label):
            table_console.print(build_cohort_table(f"user_retention: {group_label}", group_user_cohort_rows_by_label[group_label], retention_days))
        table_console.print(build_cohort_table("conversation_retention: overall", overall_conversation_cohort_rows, retention_days))
        for group_label in sorted(group_conversation_cohort_rows_by_label):
            table_console.print(
                build_cohort_table(
                    f"conversation_retention: {group_label}",
                    group_conversation_cohort_rows_by_label[group_label],
                    retention_days,
                )
            )


def calculate_session_retention(user_send_times: list[int], thresholds_minutes: list[int]) -> dict[int, bool]:
    if len(user_send_times) < 2:
        return {threshold: False for threshold in thresholds_minutes}
    sorted_times = sorted(user_send_times)
    first_time = sorted_times[0]
    last_time = sorted_times[-1]
    return {
        threshold: (last_time - first_time) >= threshold * 60 * 1000 for threshold in thresholds_minutes
    }


def calculate_session_metrics(user_send_times: list[int]) -> dict[str, float | int]:
    if not user_send_times:
        return {"duration_minutes": 0.0, "message_count": 0, "messages_per_minute": 0.0}

    sorted_times = sorted(user_send_times)
    duration_minutes = (sorted_times[-1] - sorted_times[0]) / (60 * 1000)
    message_count = len(sorted_times)
    if duration_minutes <= 0:
        messages_per_minute = float(message_count)
    else:
        messages_per_minute = message_count / duration_minutes
    return {
        "duration_minutes": round(duration_minutes, 4),
        "message_count": message_count,
        "messages_per_minute": round(messages_per_minute, 4),
    }


def build_distribution_summary(values: list[float], bins: list[float], bin_labels: list[str]) -> dict[str, int]:
    distribution = {label: 0 for label in bin_labels}
    for value in values:
        for index, (lower, upper) in enumerate(zip(bins, bins[1:])):
            if lower <= value < upper:
                distribution[bin_labels[index]] += 1
                break
        else:
            if value >= bins[-1]:
                distribution[bin_labels[-1]] += 1
    return distribution


def split_conversation_sessions(conversation_key: str, send_times: list[int], switch_gap_ms: int) -> list[dict[str, Any]]:
    if not send_times:
        return []
    sorted_times = sorted(send_times)
    sessions: list[dict[str, Any]] = []
    current_session_times = [sorted_times[0]]
    for send_time in sorted_times[1:]:
        if send_time - current_session_times[-1] > switch_gap_ms:
            sessions.append(
                {
                    "conversation_key": conversation_key,
                    "start_time": current_session_times[0],
                    "send_times": current_session_times.copy(),
                }
            )
            current_session_times = [send_time]
        else:
            current_session_times.append(send_time)
    sessions.append(
        {
            "conversation_key": conversation_key,
            "start_time": current_session_times[0],
            "send_times": current_session_times.copy(),
        }
    )
    return sessions


@cli.command("session-stats")
@click.option("--path", default=DEFAULT_INPUT_PATH, show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--max-size", type=int, default=None, help="最多读取多少行 jsonl。")
@click.option(
    "--switch-gap-minutes",
    type=int,
    default=DEFAULT_SWITCH_GAP_MINUTES,
    show_default=True,
    help="相邻两条用户消息间隔超过多少分钟，记为一次 session 切分。",
)
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    default=Path("outputs/debug"),
    show_default=True,
    help="输出目录。",
)
@click.option(
    "--output-prefix",
    type=str,
    default="session_stats",
    show_default=True,
    help="输出文件前缀。",
)
@click.option(
    "--retention-thresholds",
    type=str,
    default="5,10,30,60",
    show_default=True,
    help="session 留存时长阈值（分钟），逗号分隔。",
)
def session_stats(
    path: Path,
    max_size: int | None,
    switch_gap_minutes: int,
    output_dir: Path,
    output_prefix: str,
    retention_thresholds: str,
) -> None:
    if max_size is not None and max_size <= 0:
        raise click.ClickException("--max-size 必须大于 0。")
    if switch_gap_minutes <= 0:
        raise click.ClickException("--switch-gap-minutes 必须大于 0。")

    try:
        thresholds = sorted({int(text.strip()) for text in retention_thresholds.split(",") if text.strip()})
    except ValueError as exc:
        raise click.ClickException(f"--retention-thresholds 格式错误: {retention_thresholds}") from exc
    if not thresholds:
        thresholds = DEFAULT_SESSION_RETENTION_THRESHOLDS.copy()
    if any(threshold <= 0 for threshold in thresholds):
        raise click.ClickException("--retention-thresholds 中的分钟数必须都大于 0。")

    cprint("开始计算 session 统计...", style="cyan")
    cprint(f"数据路径: {path.as_posix()}", style="cyan")
    cprint(f"session 切分间隔: {switch_gap_minutes} 分钟", style="cyan")
    cprint(f"留存阈值: {thresholds} 分钟", style="cyan")

    conversation_messages: dict[str, list[int]] = {}
    group_conversation_messages: dict[str, dict[str, list[int]]] = {}
    total_user_messages_by_group: dict[str, int] = {}
    total_user_messages = 0
    switch_gap_ms = switch_gap_minutes * 60 * 1000
    rows, rows_read = iter_chat_rows(path, max_size)
    for row in rows:
        user_id = str(row.get("user_id", "")).strip()
        bot_id = str(row.get("bot_id", "")).strip()
        gpt_type = row.get("gpt_type")
        if not user_id or not bot_id:
            continue
        conversation_key = f"{user_id}|{bot_id}"
        group_label = f"gpt_type={gpt_type}"
        messages = row.get("messages", [])
        if not isinstance(messages, list):
            continue
        for message in messages:
            if not isinstance(message, dict):
                continue
            identify = str(message.get("identify", "")).strip().lower()
            send_time = message.get("send_time")
            # 用户决策点：session 口径只统计用户消息，不包含顾问回复。
            if identify == "user" and isinstance(send_time, (int, float)) and send_time > 0:
                conversation_messages.setdefault(conversation_key, []).append(int(send_time))
                group_conversation_messages.setdefault(group_label, {}).setdefault(conversation_key, []).append(int(send_time))
                total_user_messages_by_group[group_label] = total_user_messages_by_group.get(group_label, 0) + 1
                total_user_messages += 1

    cprint(f"读取行数: {rows_read}", style="cyan")
    cprint(f"总用户消息数: {total_user_messages}", style="cyan")
    cprint(f"独立 conversation 数: {len(conversation_messages)}", style="cyan")

    sessions: list[dict[str, Any]] = []
    for conversation_key, send_times in conversation_messages.items():
        sessions.extend(split_conversation_sessions(conversation_key, send_times, switch_gap_ms))
    cprint(f"切分后 session 数: {len(sessions)}", style="cyan")
    overall_summary = build_session_stats_summary(sessions, thresholds)
    grouped_summary_by_gpt_type: dict[str, Any] = {}
    for group_label in sorted(group_conversation_messages):
        group_sessions: list[dict[str, Any]] = []
        for conversation_key, send_times in group_conversation_messages[group_label].items():
            group_sessions.extend(split_conversation_sessions(conversation_key, send_times, switch_gap_ms))
        group_summary = build_session_stats_summary(group_sessions, thresholds)
        grouped_summary_by_gpt_type[group_label] = {
            "metadata": {
                "group_label": group_label,
                "message_scope": "user_only",
                "total_user_messages": total_user_messages_by_group.get(group_label, 0),
                "unique_conversations": len(group_conversation_messages[group_label]),
                "total_sessions": group_summary["total_sessions"],
            },
            "session_retention": group_summary["session_retention"],
            "duration_distribution_minutes": group_summary["duration_distribution_minutes"],
            "message_count_distribution": group_summary["message_count_distribution"],
            "frequency_distribution_per_minute": group_summary["frequency_distribution_per_minute"],
            "session_metrics_summary": group_summary["session_metrics_summary"],
            "session_avg_metrics": group_summary["session_avg_metrics"],
        }

    result_summary: dict[str, Any] = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "data_path": str(path),
            "message_scope": "user_only",
            "rows_read": rows_read,
            "total_user_messages": total_user_messages,
            "unique_conversations": len(conversation_messages),
            "total_sessions": overall_summary["total_sessions"],
            "switch_gap_minutes": switch_gap_minutes,
            "retention_thresholds_minutes": thresholds,
        },
        "session_retention": overall_summary["session_retention"],
        "duration_distribution_minutes": overall_summary["duration_distribution_minutes"],
        "message_count_distribution": overall_summary["message_count_distribution"],
        "frequency_distribution_per_minute": overall_summary["frequency_distribution_per_minute"],
        "session_metrics_summary": overall_summary["session_metrics_summary"],
        "session_avg_metrics": overall_summary["session_avg_metrics"],
        "grouped_by_gpt_type": grouped_summary_by_gpt_type,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    json_output_path = output_dir / f"{output_prefix}_result.json"
    json_output_path.write_text(json.dumps(result_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    cprint(f"JSON 结果已保存: {json_output_path}", style="green")

    csv_output_path = output_dir / f"{output_prefix}_sessions.csv"
    csv_headers = ["conversation_key", "start_time", "duration_minutes", "message_count", "messages_per_minute", *[f"retained_{threshold}m" for threshold in thresholds]]
    with csv_output_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(csv_headers)
        for session in sessions:
            writer.writerow(
                [
                    str(session["conversation_key"]),
                    str(session["start_time"]),
                    str(session["duration_minutes"]),
                    str(session["message_count"]),
                    str(session["messages_per_minute"]),
                    *["1" if session[f"retained_{threshold}m"] else "0" for threshold in thresholds],
                ]
            )
    cprint(f"CSV 明细已保存: {csv_output_path}", style="green")

    cprint("\n=== Session Retention Summary ===", style="bold cyan")
    retention_table = Table(show_header=True, box=None, pad_edge=False, padding=(0, 2))
    retention_table.add_column("留存时长", header_style="bold cyan", style="cyan")
    retention_table.add_column("留存数", header_style="bold cyan", style="cyan", justify="right")
    retention_table.add_column("总数", header_style="bold cyan", style="cyan", justify="right")
    retention_table.add_column("留存率", header_style="bold cyan", style="cyan", justify="right")
    for threshold in thresholds:
        rate = overall_summary["session_retention"][f"{threshold}m"]
        retention_table.add_row(
            f"{threshold}分钟",
            str(rate["retained_count"]),
            str(rate["total_count"]),
            f"{float(rate['retention_rate_percent']):.2f}%",
        )
    console.print(retention_table)

    cprint("\n=== Session Metrics Summary ===", style="bold green")
    console.print(
        build_metrics_table(
            [
                ("Session 时长(分钟)", result_summary["session_metrics_summary"]["duration_minutes"]),
                ("Session 用户消息数", result_summary["session_metrics_summary"]["message_count"]),
                ("Session 频率(消息/分钟)", result_summary["session_metrics_summary"]["messages_per_minute"]),
            ]
        )
    )

    cprint("\n=== Session Average Metrics ===", style="bold yellow")
    avg_table = Table(show_header=True, box=None, pad_edge=False, padding=(0, 2))
    avg_table.add_column("指标", header_style="bold yellow", style="yellow")
    avg_table.add_column("平均值", header_style="bold yellow", style="yellow", justify="right")
    avg_metric_labels = {
        "avg_session_duration_minutes": "平均 Session 时长(分钟)",
        "avg_messages_per_session": "平均 Session 用户消息数",
        "avg_messages_per_minute": "平均发送频率(消息/分钟)",
    }
    for key, value in result_summary["session_avg_metrics"].items():
        avg_table.add_row(avg_metric_labels.get(key, key), str(value))
    console.print(avg_table)

    cprint("\n=== Session Group Summary By gpt_type ===", style="bold blue")
    group_table = Table(show_header=True, box=None, pad_edge=False, padding=(0, 2))
    group_table.add_column("分组", header_style="bold blue", style="blue")
    group_table.add_column("Session数", header_style="bold blue", style="blue", justify="right")
    group_table.add_column("平均用户消息数", header_style="bold blue", style="blue", justify="right")
    for threshold in thresholds:
        group_table.add_column(f"{threshold}分钟留存率", header_style="bold blue", style="blue", justify="right")
    for group_label, group_summary in grouped_summary_by_gpt_type.items():
        retention_cells = [
            f"{float(group_summary['session_retention'][f'{threshold}m']['retention_rate_percent']):.2f}%"
            for threshold in thresholds
        ]
        group_table.add_row(
            group_label,
            str(group_summary["metadata"]["total_sessions"]),
            str(group_summary["session_avg_metrics"]["avg_messages_per_session"]),
            *retention_cells,
        )
    console.print(group_table)

    cprint("\n=== Distribution Summary ===", style="bold magenta")
    dist_table = Table(show_header=True, box=None, pad_edge=False, padding=(0, 2))
    dist_table.add_column("分布类型", header_style="bold magenta", style="magenta")
    dist_table.add_column("分桶", header_style="bold magenta", style="magenta")
    dist_table.add_column("数量", header_style="bold magenta", style="magenta", justify="right")
    dist_table.add_column("占比", header_style="bold magenta", style="magenta", justify="right")
    for dist_type, dist_data in [
        ("时长分布", overall_summary["duration_distribution_minutes"]),
        ("用户消息数分布", overall_summary["message_count_distribution"]),
        ("频率分布", overall_summary["frequency_distribution_per_minute"]),
    ]:
        for index, (bucket, count) in enumerate(dist_data.items()):
            prefix = dist_type if index == 0 else ""
            total_sessions = overall_summary["total_sessions"]
            pct = (count / total_sessions * 100) if total_sessions > 0 else 0.0
            dist_table.add_row(prefix, bucket, str(count), f"{pct:.1f}%")
    console.print(dist_table)


if __name__ == "__main__":
    cli()
