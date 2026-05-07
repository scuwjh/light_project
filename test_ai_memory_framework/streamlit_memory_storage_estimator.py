from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

try:
    import tiktoken
except ImportError:  # pragma: no cover - 页面运行环境一般会带这个依赖，这里只做兜底。
    tiktoken = None


DEFAULT_SIMULATION_DAYS = 180
DEFAULT_DAU = 60_000
DEFAULT_NEW_USERS_PER_DAY = 10_000
DEFAULT_DAILY_TOTAL_MESSAGES = 3_500_000
DEFAULT_DAILY_MESSAGE_GROWTH_PERCENT = 0.0
DEFAULT_FACTS_PER_MESSAGE = 0.30
DEFAULT_FACT_TO_RETAINED_PERCENT = 61.5
DEFAULT_INITIAL_TOTAL_MEMORIES = 0
DEFAULT_INITIAL_HOT_MEMORIES = 0

DEFAULT_DELETE_COMPRESS_CURVE_PERCENT_POINTS = [
    (0, 0.0),
    (1, 10.0),
    (3, 8.0),
    (7, 5.0),
    (14, 3.0),
    (30, 1.0),
    (60, 0.2),
]

DEFAULT_CONVERSATION_HOT_CURVE_PERCENT_POINTS = [
    (0, 100.0),
    (1, 15.1),
    (2, 5.7),
    (3, 3.6),
    (4, 2.5),
    (5, 1.8),
    (6, 1.5),
    (7, 1.3),
    (8, 1.1),
    (9, 0.9),
    (10, 0.8),
    (11, 0.7),
    (12, 0.7),
    (13, 0.6),
    (14, 0.6),
    (15, 0.4),
    (16, 0.5),
    (17, 2.1),
    (18, 0.0),
]

UNIT_MODE_RAW = "原始值"
UNIT_MODE_COMPACT = "自动压缩"
SETTING_MODE_QUICK = "快速设置"
SETTING_MODE_CURVE = "曲线设置"
CHART_AXIS_LABEL_EXPR = "replace(replace(replace(format(datum.value, '~s'), 'G', 'b'), 'M', 'm'), 'T', 't')"
DEFAULT_TOKEN_SAMPLE_RUNS_DIR = Path("outputs/memory_simulator/runs")
DEFAULT_TOKEN_ENCODING_NAME = "cl100k_base"
DEFAULT_TOKEN_SAMPLE_INPUT_KEYWORD = "chaiting_model175"
DEFAULT_TOKEN_SAMPLE_FACT_NAME = "v3.3.2"
DEFAULT_TOKEN_SAMPLE_UPDATE_NAME = "update_v3"
DEFAULT_TOKEN_SAMPLE_MODEL_NAME = "gpt-oss-120b-v5"
DEFAULT_TOKEN_SAMPLE_WINDOW_SIZE = 20
DEFAULT_INPUT_TOKEN_PRICE_PER_1M_USD = 0.03
DEFAULT_OUTPUT_TOKEN_PRICE_PER_1M_USD = 0.19
DEFAULT_CACHE_RATIO = 0.0
DEFAULT_CACHED_INPUT_PRICE_MULTIPLIER = 0.1
DEFAULT_USER_MESSAGES_PER_CHUNK = 20
DEFAULT_USER_MESSAGES_PER_USER = 100
DEFAULT_USER_COST_USD = 0.003
DEFAULT_DAILY_NEW_SESSIONS = 184_728.57
DEFAULT_MEMORY_ELIGIBLE_SESSION_RATIO = 0.5305
DEFAULT_MEMORY_ELIGIBLE_MESSAGE_RATIO = 0.9388

# Session retention 默认配置
DEFAULT_SESSION_RETENTION_THRESHOLDS_MINUTES = [5, 10, 30, 60]
DEFAULT_SESSION_RETENTION_FILE = Path("outputs/debug/session_stats_result.json")
DEFAULT_SESSION_RETENTION_5M = 0.15  # 15%
DEFAULT_SESSION_RETENTION_10M = 0.10  # 10%
DEFAULT_SESSION_RETENTION_30M = 0.05  # 5%
DEFAULT_SESSION_RETENTION_1H = 0.03  # 3%
DEFAULT_AVG_SESSION_DURATION_MINUTES = 8.0
DEFAULT_AVG_MESSAGES_PER_SESSION = 15.0
DEFAULT_AVG_MESSAGES_PER_MINUTE = 2.0
DEFAULT_P20_SESSION_DURATION_MINUTES = DEFAULT_AVG_SESSION_DURATION_MINUTES
DEFAULT_P50_SESSION_DURATION_MINUTES = DEFAULT_AVG_SESSION_DURATION_MINUTES
DEFAULT_P70_SESSION_DURATION_MINUTES = DEFAULT_AVG_SESSION_DURATION_MINUTES
DEFAULT_P90_SESSION_DURATION_MINUTES = DEFAULT_AVG_SESSION_DURATION_MINUTES
DEFAULT_P99_SESSION_DURATION_MINUTES = DEFAULT_AVG_SESSION_DURATION_MINUTES
DEFAULT_P20_MESSAGES_PER_SESSION = DEFAULT_AVG_MESSAGES_PER_SESSION
DEFAULT_P50_MESSAGES_PER_SESSION = DEFAULT_AVG_MESSAGES_PER_SESSION
DEFAULT_P70_MESSAGES_PER_SESSION = DEFAULT_AVG_MESSAGES_PER_SESSION
DEFAULT_P90_MESSAGES_PER_SESSION = DEFAULT_AVG_MESSAGES_PER_SESSION
DEFAULT_P99_MESSAGES_PER_SESSION = DEFAULT_AVG_MESSAGES_PER_SESSION
DEFAULT_P20_MESSAGES_PER_MINUTE = DEFAULT_AVG_MESSAGES_PER_MINUTE
DEFAULT_P50_MESSAGES_PER_MINUTE = DEFAULT_AVG_MESSAGES_PER_MINUTE
DEFAULT_P70_MESSAGES_PER_MINUTE = DEFAULT_AVG_MESSAGES_PER_MINUTE
DEFAULT_P90_MESSAGES_PER_MINUTE = DEFAULT_AVG_MESSAGES_PER_MINUTE
DEFAULT_P99_MESSAGES_PER_MINUTE = DEFAULT_AVG_MESSAGES_PER_MINUTE


def get_token_encoder() -> Any | None:
    if tiktoken is None:
        return None
    return tiktoken.get_encoding(DEFAULT_TOKEN_ENCODING_NAME)


TOKEN_ENCODER = get_token_encoder()


def count_text_tokens(text: str) -> int:
    content = str(text or "")
    if not content:
        return 0
    if TOKEN_ENCODER is None:
        return len(content)
    return len(TOKEN_ENCODER.encode(content))


def load_session_retention_defaults(path: Path = DEFAULT_SESSION_RETENTION_FILE) -> dict[str, Any]:
    """从 session_stats 结果文件加载 session retention 默认值。"""
    defaults = {
        "session_retention_5m": DEFAULT_SESSION_RETENTION_5M,
        "session_retention_10m": DEFAULT_SESSION_RETENTION_10M,
        "session_retention_30m": DEFAULT_SESSION_RETENTION_30M,
        "session_retention_1h": DEFAULT_SESSION_RETENTION_1H,
        "avg_session_duration_minutes": DEFAULT_AVG_SESSION_DURATION_MINUTES,
        "avg_messages_per_session": DEFAULT_AVG_MESSAGES_PER_SESSION,
        "avg_messages_per_minute": DEFAULT_AVG_MESSAGES_PER_MINUTE,
        "p20_session_duration_minutes": DEFAULT_P20_SESSION_DURATION_MINUTES,
        "p50_session_duration_minutes": DEFAULT_P50_SESSION_DURATION_MINUTES,
        "p70_session_duration_minutes": DEFAULT_P70_SESSION_DURATION_MINUTES,
        "p90_session_duration_minutes": DEFAULT_P90_SESSION_DURATION_MINUTES,
        "p99_session_duration_minutes": DEFAULT_P99_SESSION_DURATION_MINUTES,
        "p20_messages_per_session": DEFAULT_P20_MESSAGES_PER_SESSION,
        "p50_messages_per_session": DEFAULT_P50_MESSAGES_PER_SESSION,
        "p70_messages_per_session": DEFAULT_P70_MESSAGES_PER_SESSION,
        "p90_messages_per_session": DEFAULT_P90_MESSAGES_PER_SESSION,
        "p99_messages_per_session": DEFAULT_P99_MESSAGES_PER_SESSION,
        "p20_messages_per_minute": DEFAULT_P20_MESSAGES_PER_MINUTE,
        "p50_messages_per_minute": DEFAULT_P50_MESSAGES_PER_MINUTE,
        "p70_messages_per_minute": DEFAULT_P70_MESSAGES_PER_MINUTE,
        "p90_messages_per_minute": DEFAULT_P90_MESSAGES_PER_MINUTE,
        "p99_messages_per_minute": DEFAULT_P99_MESSAGES_PER_MINUTE,
        "loaded_from_file": False,
        "source_file": None,
    }
    
    if not path.exists():
        return defaults
    
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        session_retention = data.get("session_retention", {})
        avg_metrics = data.get("session_avg_metrics", {})
        metrics_summary = data.get("session_metrics_summary", {})
        duration_summary = metrics_summary.get("duration_minutes", {})
        message_summary = metrics_summary.get("message_count", {})
        frequency_summary = metrics_summary.get("messages_per_minute", {})
        
        # 解析 retention 阈值
        if "5m" in session_retention:
            defaults["session_retention_5m"] = session_retention["5m"].get("retention_rate", DEFAULT_SESSION_RETENTION_5M)
        if "10m" in session_retention:
            defaults["session_retention_10m"] = session_retention["10m"].get("retention_rate", DEFAULT_SESSION_RETENTION_10M)
        if "30m" in session_retention:
            defaults["session_retention_30m"] = session_retention["30m"].get("retention_rate", DEFAULT_SESSION_RETENTION_30M)
        if "60m" in session_retention:
            defaults["session_retention_1h"] = session_retention["60m"].get("retention_rate", DEFAULT_SESSION_RETENTION_1H)
        
        # 解析平均值指标
        defaults["avg_session_duration_minutes"] = avg_metrics.get("avg_session_duration_minutes", DEFAULT_AVG_SESSION_DURATION_MINUTES)
        defaults["avg_messages_per_session"] = avg_metrics.get("avg_messages_per_session", DEFAULT_AVG_MESSAGES_PER_SESSION)
        defaults["avg_messages_per_minute"] = avg_metrics.get("avg_messages_per_minute", DEFAULT_AVG_MESSAGES_PER_MINUTE)
        defaults["p20_session_duration_minutes"] = duration_summary.get(
            "p20",
            duration_summary.get("p10", defaults["avg_session_duration_minutes"]),
        )
        defaults["p50_session_duration_minutes"] = duration_summary.get("p50", defaults["avg_session_duration_minutes"])
        defaults["p70_session_duration_minutes"] = duration_summary.get(
            "p70",
            duration_summary.get("p50", defaults["avg_session_duration_minutes"]),
        )
        defaults["p90_session_duration_minutes"] = duration_summary.get("p90", defaults["avg_session_duration_minutes"])
        defaults["p99_session_duration_minutes"] = duration_summary.get(
            "p99",
            duration_summary.get("p90", defaults["avg_session_duration_minutes"]),
        )
        defaults["p20_messages_per_session"] = message_summary.get(
            "p20",
            message_summary.get("p10", defaults["avg_messages_per_session"]),
        )
        defaults["p50_messages_per_session"] = message_summary.get("p50", defaults["avg_messages_per_session"])
        defaults["p70_messages_per_session"] = message_summary.get(
            "p70",
            message_summary.get("p50", defaults["avg_messages_per_session"]),
        )
        defaults["p90_messages_per_session"] = message_summary.get("p90", defaults["avg_messages_per_session"])
        defaults["p99_messages_per_session"] = message_summary.get(
            "p99",
            message_summary.get("p90", defaults["avg_messages_per_session"]),
        )
        defaults["p20_messages_per_minute"] = frequency_summary.get(
            "p20",
            frequency_summary.get("p10", defaults["avg_messages_per_minute"]),
        )
        defaults["p50_messages_per_minute"] = frequency_summary.get("p50", defaults["avg_messages_per_minute"])
        defaults["p70_messages_per_minute"] = frequency_summary.get(
            "p70",
            frequency_summary.get("p50", defaults["avg_messages_per_minute"]),
        )
        defaults["p90_messages_per_minute"] = frequency_summary.get("p90", defaults["avg_messages_per_minute"])
        defaults["p99_messages_per_minute"] = frequency_summary.get(
            "p99",
            frequency_summary.get("p90", defaults["avg_messages_per_minute"]),
        )

        defaults["loaded_from_file"] = True
        defaults["source_file"] = str(path)
    except (json.JSONDecodeError, KeyError, TypeError):
        pass

    return defaults


def _normalize_token_sample_text(value: str) -> str:
    return str(value or "").strip().lower().replace("_", ".")


def is_target_token_sample_run(*, run_path: Path, summary: dict[str, Any]) -> bool:
    input_file = str(summary.get("input_file", "")).strip().lower()
    if DEFAULT_TOKEN_SAMPLE_INPUT_KEYWORD not in input_file:
        return False

    fact_prompt_name = str(summary.get("fact_prompt_name", "")).strip()
    update_prompt_name = str(summary.get("update_prompt_name", "")).strip()
    model_name = str(summary.get("model_name", "")).strip()
    window_size = int(summary.get("window_size") or 0)
    ingest_mode = str(summary.get("ingest_mode", "")).strip().lower()

    return (
        fact_prompt_name == DEFAULT_TOKEN_SAMPLE_FACT_NAME
        and update_prompt_name == DEFAULT_TOKEN_SAMPLE_UPDATE_NAME
        and model_name == DEFAULT_TOKEN_SAMPLE_MODEL_NAME
        and (window_size == DEFAULT_TOKEN_SAMPLE_WINDOW_SIZE or ingest_mode == f"window_{DEFAULT_TOKEN_SAMPLE_WINDOW_SIZE}")
    )


def load_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                rows.append(parsed)
    return rows


def resolve_repo_path(path_text: str) -> Path:
    path = Path(path_text)
    if path.is_absolute():
        return path
    return Path.cwd() / path


def has_row_error(error_value: Any) -> bool:
    if error_value is None:
        return False
    if isinstance(error_value, str):
        return bool(error_value.strip())
    return True


def fit_linear_relation(*, xs: list[float], ys: list[float]) -> dict[str, float]:
    if not xs or not ys or len(xs) != len(ys):
        return {
            "intercept": 0.0,
            "slope": 0.0,
            "r2": 0.0,
            "sample_count": 0.0,
        }

    sample_count = len(xs)
    x_mean = sum(xs) / sample_count
    y_mean = sum(ys) / sample_count
    denominator = sum((value - x_mean) ** 2 for value in xs)
    if denominator <= 0:
        slope = 0.0
        intercept = y_mean
    else:
        numerator = sum((x_value - x_mean) * (y_value - y_mean) for x_value, y_value in zip(xs, ys, strict=False))
        slope = numerator / denominator
        intercept = y_mean - slope * x_mean

    predictions = [intercept + slope * value for value in xs]
    total_variance = sum((value - y_mean) ** 2 for value in ys)
    residual_variance = sum((value - prediction) ** 2 for value, prediction in zip(ys, predictions, strict=False))
    r2 = 1.0 - (residual_variance / total_variance) if total_variance > 0 else 0.0
    return {
        "intercept": intercept,
        "slope": slope,
        "r2": r2,
        "sample_count": float(sample_count),
    }


def has_usage_tokens(row: dict[str, Any]) -> bool:
    usage = row.get("usage")
    return isinstance(usage, dict) and usage.get("total_tokens") is not None


@st.cache_data(show_spinner=False)
def build_token_estimation_profile(runs_dir_text: str) -> dict[str, Any] | None:
    runs_dir = Path(runs_dir_text)
    candidate_runs: list[tuple[str, float, Path, dict[str, Any]]] = []

    for run_path in sorted(runs_dir.glob("*.json")):
        try:
            summary = json.loads(run_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(summary, dict):
            continue
        if not is_target_token_sample_run(run_path=run_path, summary=summary):
            continue
        results_file = resolve_repo_path(str(summary.get("results_file", "")))
        if not results_file.exists():
            continue
        candidate_runs.append((str(summary.get("generated_at", "")), run_path.stat().st_mtime, run_path, summary))

    if not candidate_runs:
        return None

    _, _, selected_run_path, selected_summary = sorted(candidate_runs, key=lambda item: (item[0], item[1]), reverse=True)[0]
    result_file = resolve_repo_path(str(selected_summary.get("results_file", "")))
    rows = load_jsonl_rows(result_file)
    usable_rows = [row for row in rows if not has_row_error(row.get("error")) and has_usage_tokens(row)]
    if not usable_rows:
        return None

    prompt_tokens = [float((row.get("usage") or {}).get("prompt_tokens", 0) or 0) for row in usable_rows]
    completion_tokens = [float((row.get("usage") or {}).get("completion_tokens", 0) or 0) for row in usable_rows]
    total_tokens = [float((row.get("usage") or {}).get("total_tokens", 0) or 0) for row in usable_rows]
    cached_tokens = [
        float((((row.get("usage") or {}).get("prompt_tokens_details") or {}).get("cached_tokens", 0)) or 0)
        for row in usable_rows
    ]
    message_counts = [len(row.get("messages") or []) for row in usable_rows]
    avg_messages_per_chunk = mean(message_counts)
    avg_prompt_tokens_per_chunk = mean(prompt_tokens)
    avg_completion_tokens_per_chunk = mean(completion_tokens)
    avg_total_tokens_per_chunk = mean(total_tokens)
    avg_cached_prompt_tokens_per_chunk = mean(cached_tokens)

    return {
        "selected_run_file": selected_run_path.name,
        "selected_run_token": str(selected_summary.get("run_token", "")).strip(),
        "selected_results_file": str(selected_summary.get("results_file", "")).strip(),
        "generated_at": str(selected_summary.get("generated_at", "")).strip(),
        "window_size": int(selected_summary.get("window_size") or 0),
        "sample_round_count": len(rows),
        "usable_round_count": len(usable_rows),
        "error_count": int(selected_summary.get("error_count") or 0),
        "error_ratio": (int(selected_summary.get("error_count") or 0) / len(rows)) if rows else 0.0,
        "avg_messages_per_chunk": avg_messages_per_chunk,
        "avg_prompt_tokens_per_chunk": avg_prompt_tokens_per_chunk,
        "avg_completion_tokens_per_chunk": avg_completion_tokens_per_chunk,
        "avg_total_tokens_per_chunk": avg_total_tokens_per_chunk,
        "avg_cached_prompt_tokens_per_chunk": avg_cached_prompt_tokens_per_chunk,
        "cache_ratio": (
            avg_cached_prompt_tokens_per_chunk / avg_prompt_tokens_per_chunk if avg_prompt_tokens_per_chunk > 0 else 0.0
        ),
    }


def estimate_linear_stage_tokens(
    *,
    round_count: float,
    user_prompt_tokens: float,
    relation: dict[str, float],
) -> float:
    raw_intercept = float(relation.get("intercept", 0.0) or 0.0)
    raw_slope = float(relation.get("slope", 0.0) or 0.0)
    # 业务决策点：线性拟合在小样本上可能出现负截距/负斜率，但 token 消耗本身不可能为负，
    # 所以实际投影时统一截断到 0，避免把统计噪声放大成业务侧的负成本。
    intercept = max(raw_intercept, 0.0)
    slope = max(raw_slope, 0.0)
    return max(round_count * intercept + user_prompt_tokens * slope, 0.0)


def append_token_estimates(
    *,
    results_df: pd.DataFrame,
    token_profile: dict[str, Any],
    input_token_price_per_1m_usd: float,
    output_token_price_per_1m_usd: float,
    cache_ratio: float,
) -> pd.DataFrame:
    estimated_df = results_df.copy()
    chunk_size = max(float(token_profile.get("window_size", 0) or token_profile.get("avg_messages_per_chunk", 0.0) or 0.0), 1.0)
    avg_prompt_tokens_per_chunk = max(float(token_profile.get("avg_prompt_tokens_per_chunk", 0.0) or 0.0), 0.0)
    avg_completion_tokens_per_chunk = max(float(token_profile.get("avg_completion_tokens_per_chunk", 0.0) or 0.0), 0.0)
    avg_cached_prompt_tokens_per_chunk = max(
        float(token_profile.get("avg_cached_prompt_tokens_per_chunk", 0.0) or 0.0),
        0.0,
    )

    message_base_column = "memory_eligible_messages" if "memory_eligible_messages" in estimated_df.columns else "daily_messages"
    estimated_df["estimated_chunk_count"] = estimated_df[message_base_column] / chunk_size
    estimated_df["total_input_tokens"] = estimated_df["estimated_chunk_count"] * avg_prompt_tokens_per_chunk
    estimated_df["total_output_tokens"] = estimated_df["estimated_chunk_count"] * avg_completion_tokens_per_chunk
    # 业务决策点：web 口径切到 window_20 后，cache 直接取这次真实 usage 的 cached_tokens 平均值，
    # 不再用旧的“固定 prompt 基线”近似，避免页面继续保留过时的高 cache 占比。
    estimated_df["cacheable_input_tokens"] = estimated_df["estimated_chunk_count"] * avg_cached_prompt_tokens_per_chunk
    estimated_df["cacheable_input_ratio"] = float(token_profile.get("cache_ratio", 0.0) or 0.0)
    normalized_cache_ratio = min(max(float(cache_ratio or 0.0), 0.0), 1.0)
    estimated_df["configured_cache_ratio"] = normalized_cache_ratio
    # 用户决策点：页面缓存比例直接参与计费估算；命中的输入 token 按原始输入价格的 0.1 倍计算。
    effective_input_token_price_per_1m_usd = float(input_token_price_per_1m_usd or 0.0) * (
        (1 - normalized_cache_ratio) + normalized_cache_ratio * DEFAULT_CACHED_INPUT_PRICE_MULTIPLIER
    )
    estimated_df["input_token_cost_usd"] = (
        estimated_df["total_input_tokens"] / 1_000_000 * effective_input_token_price_per_1m_usd
    )
    estimated_df["output_token_cost_usd"] = (
        estimated_df["total_output_tokens"] / 1_000_000 * float(output_token_price_per_1m_usd or 0.0)
    )
    estimated_df["daily_total_cost_usd"] = estimated_df["input_token_cost_usd"] + estimated_df["output_token_cost_usd"]
    estimated_df["cumulative_total_cost_usd"] = estimated_df["daily_total_cost_usd"].cumsum()
    estimated_df["daily_total_tokens"] = estimated_df["total_input_tokens"] + estimated_df["total_output_tokens"]
    estimated_df["cumulative_total_tokens"] = estimated_df["daily_total_tokens"].cumsum()
    estimated_df["estimated_user_count_at_100_messages"] = estimated_df[message_base_column] / DEFAULT_USER_MESSAGES_PER_USER
    estimated_df["estimated_user_scale_cost_usd"] = (
        estimated_df["estimated_user_count_at_100_messages"] * DEFAULT_USER_COST_USD
    )
    return estimated_df


def format_count(value: float, *, unit_mode: str = UNIT_MODE_RAW) -> str:
    rounded_value = int(round(value))
    if unit_mode == UNIT_MODE_COMPACT:
        abs_value = abs(rounded_value)
        if abs_value >= 1_000_000_000:
            return f"{int(round(rounded_value / 1_000_000_000))}b"
        if abs_value >= 1_000_000:
            return f"{int(round(rounded_value / 1_000_000))}m"
        if abs_value >= 1_000:
            return f"{int(round(rounded_value / 1_000))}k"
        return str(rounded_value)
    return f"{rounded_value:,}"


def format_percent(value: float) -> str:
    return f"{value * 100:.2f}%"


def format_percent_compact(value: float) -> str:
    return f"{int(round(value * 100))}%"


def build_ratio_curve_points_from_percent_points(
    *,
    percent_points: list[tuple[int, float]],
    force_day0_percent: float,
) -> list[tuple[int, float]]:
    normalized_points: dict[int, float] = {}
    for day, percent in percent_points:
        if int(day) < 0:
            continue
        normalized_points[int(day)] = max(0.0, min(100.0, float(percent)))

    # 业务决策点：Day0 代表记忆刚创建完的状态，删除曲线固定从 0% 开始，
    # 热存曲线固定从 100% 开始，避免用户误改初始状态导致模型口径混乱。
    normalized_points[0] = max(0.0, min(100.0, force_day0_percent))
    return sorted((day, percent / 100.0) for day, percent in normalized_points.items())


def build_ratio_curve_points_from_editor(
    *,
    frame: pd.DataFrame,
    day_column: str,
    value_column: str,
    force_day0_percent: float,
) -> list[tuple[int, float]]:
    percent_points: list[tuple[int, float]] = []
    for _, row in frame.iterrows():
        raw_day = row.get(day_column)
        raw_value = row.get(value_column)
        if pd.isna(raw_day) or pd.isna(raw_value):
            continue
        try:
            day = int(raw_day)
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if day < 0:
            continue
        percent_points.append((day, value))

    if not percent_points:
        percent_points = [(0, force_day0_percent)]
    return build_ratio_curve_points_from_percent_points(
        percent_points=percent_points,
        force_day0_percent=force_day0_percent,
    )


def interpolate_curve_ratio(*, age_days: int, curve_points: list[tuple[int, float]]) -> float:
    if age_days <= 0:
        return curve_points[0][1]

    for (left_day, left_ratio), (right_day, right_ratio) in zip(curve_points, curve_points[1:]):
        if age_days <= right_day:
            progress = (age_days - left_day) / max(right_day - left_day, 1)
            return left_ratio + (right_ratio - left_ratio) * progress

    return curve_points[-1][1]


def build_chart_axis(unit_mode: str) -> alt.Axis:
    if unit_mode == UNIT_MODE_COMPACT:
        return alt.Axis(format="~s", labelExpr=CHART_AXIS_LABEL_EXPR, title=None)
    return alt.Axis(format=",.0f", title=None)


def build_chart_rows(
    *,
    results_df: pd.DataFrame,
    series_map: dict[str, str],
    unit_mode: str,
) -> pd.DataFrame:
    chart_df = results_df[["day", *series_map.keys()]].rename(columns={"day": "天数", **series_map}).melt(
        id_vars=["天数"],
        var_name="系列",
        value_name="数值",
    )
    chart_df["数值"] = chart_df["数值"].map(lambda value: int(round(float(value))))
    chart_df["显示值"] = chart_df["数值"].map(lambda value: format_count(float(value), unit_mode=unit_mode))
    return chart_df


def render_trend_chart(
    *,
    results_df: pd.DataFrame,
    series_map: dict[str, str],
    unit_mode: str,
    height: int = 360,
) -> None:
    chart_df = build_chart_rows(results_df=results_df, series_map=series_map, unit_mode=unit_mode)
    color_domain = list(series_map.values())
    line_chart = (
        alt.Chart(chart_df)
        .mark_line(strokeWidth=3)
        .encode(
            x=alt.X("天数:Q", axis=alt.Axis(format=".0f", tickMinStep=1), title="天数"),
            y=alt.Y("数值:Q", axis=build_chart_axis(unit_mode)),
            color=alt.Color("系列:N", scale=alt.Scale(domain=color_domain), legend=alt.Legend(title=None)),
            tooltip=[
                alt.Tooltip("天数:Q", title="天数", format=".0f"),
                alt.Tooltip("系列:N", title="系列"),
                alt.Tooltip("显示值:N", title="数值"),
            ],
        )
        .properties(height=height)
    )
    st.altair_chart(line_chart, use_container_width=True)


def build_display_table(*, results_df: pd.DataFrame, unit_mode: str) -> pd.DataFrame:
    table_data: dict[str, Any] = {
        "天数": results_df["day"].map(lambda value: int(round(float(value)))),
        "当日消息量": results_df["daily_messages"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "当日新Session数": results_df["daily_new_sessions"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "可进入记忆Session数": results_df["memory_eligible_sessions"].map(
            lambda value: format_count(float(value), unit_mode=unit_mode)
        ),
        "可进入记忆消息量": results_df["memory_eligible_messages"].map(
            lambda value: format_count(float(value), unit_mode=unit_mode)
        ),
        "可进入记忆Session占比": results_df["memory_eligible_session_ratio"].map(format_percent_compact),
        "可进入记忆消息占比": results_df["memory_eligible_message_ratio"].map(format_percent_compact),
        "当日提取事实数": results_df["extracted_facts"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "当日新增留存记忆量": results_df["new_retained_memories"].map(
            lambda value: format_count(float(value), unit_mode=unit_mode)
        ),
        "当日删除/压缩量": results_df["deleted_or_compressed"].map(
            lambda value: format_count(float(value), unit_mode=unit_mode)
        ),
        "当日热转冷量": results_df["hot_to_cold"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "日初热存量": results_df["hot_memory_start"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "日初冷存量": results_df["cold_memory_start"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "日初总记忆量": results_df["total_memory_start"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "日末热存量": results_df["hot_memory_end"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "日末冷存量": results_df["cold_memory_end"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "日末总记忆量": results_df["total_memory_end"].map(lambda value: format_count(float(value), unit_mode=unit_mode)),
        "日末热存占比": results_df["hot_ratio_end"].map(format_percent_compact),
        # Session 级新增字段
        "Session留存5m": results_df["session_retention_5m"].map(format_percent_compact),
        "Session留存10m": results_df["session_retention_10m"].map(format_percent_compact),
        "Session留存30m": results_df["session_retention_30m"].map(format_percent_compact),
        "Session留存1h": results_df["session_retention_1h"].map(format_percent_compact),
        "Session时长avg(分)": results_df["avg_session_duration_minutes"].map(lambda v: f"{float(v):.1f}"),
        "Session时长p20(分)": results_df["p20_session_duration_minutes"].map(lambda v: f"{float(v):.1f}"),
        "Session时长p50(分)": results_df["p50_session_duration_minutes"].map(lambda v: f"{float(v):.1f}"),
        "Session时长p70(分)": results_df["p70_session_duration_minutes"].map(lambda v: f"{float(v):.1f}"),
        "Session时长p90(分)": results_df["p90_session_duration_minutes"].map(lambda v: f"{float(v):.1f}"),
        "Session时长p99(分)": results_df["p99_session_duration_minutes"].map(lambda v: f"{float(v):.1f}"),
        "平均每个新Session消息数": results_df["avg_messages_per_new_session"].map(lambda v: f"{float(v):.1f}"),
        "平均每个入记忆Session消息数": results_df["avg_messages_per_eligible_session"].map(lambda v: f"{float(v):.1f}"),
        "Session用户消息数avg": results_df["avg_messages_per_session"].map(lambda v: f"{float(v):.1f}"),
        "Session用户消息数p20": results_df["p20_messages_per_session"].map(lambda v: f"{float(v):.1f}"),
        "Session用户消息数p50": results_df["p50_messages_per_session"].map(lambda v: f"{float(v):.1f}"),
        "Session用户消息数p70": results_df["p70_messages_per_session"].map(lambda v: f"{float(v):.1f}"),
        "Session用户消息数p90": results_df["p90_messages_per_session"].map(lambda v: f"{float(v):.1f}"),
        "Session用户消息数p99": results_df["p99_messages_per_session"].map(lambda v: f"{float(v):.1f}"),
        "发送频率avg": results_df["avg_messages_per_minute"].map(lambda v: f"{float(v):.1f}"),
        "发送频率p20": results_df["p20_messages_per_minute"].map(lambda v: f"{float(v):.1f}"),
        "发送频率p50": results_df["p50_messages_per_minute"].map(lambda v: f"{float(v):.1f}"),
        "发送频率p70": results_df["p70_messages_per_minute"].map(lambda v: f"{float(v):.1f}"),
        "发送频率p90": results_df["p90_messages_per_minute"].map(lambda v: f"{float(v):.1f}"),
        "发送频率p99": results_df["p99_messages_per_minute"].map(lambda v: f"{float(v):.1f}"),
        "累计新增留存记忆量": results_df["cumulative_new_retained"].map(
            lambda value: format_count(float(value), unit_mode=unit_mode)
        ),
        "累计删除/压缩量": results_df["cumulative_deleted_or_compressed"].map(
            lambda value: format_count(float(value), unit_mode=unit_mode)
        ),
        "累计热转冷量": results_df["cumulative_hot_to_cold"].map(
            lambda value: format_count(float(value), unit_mode=unit_mode)
        ),
    }
    if {
        "daily_total_tokens",
        "total_input_tokens",
        "total_output_tokens",
        "cacheable_input_ratio",
        "daily_total_cost_usd",
        "estimated_user_scale_cost_usd",
    }.issubset(results_df.columns):
        table_data.update(
            {
                "总输入 Token": results_df["total_input_tokens"].map(
                    lambda value: format_count(float(value), unit_mode=unit_mode)
                ),
                "总输出 Token": results_df["total_output_tokens"].map(
                    lambda value: format_count(float(value), unit_mode=unit_mode)
                ),
                "可 Cache 输入占比": results_df["cacheable_input_ratio"].map(format_percent_compact),
                "当日总 Token": results_df["daily_total_tokens"].map(
                    lambda value: format_count(float(value), unit_mode=unit_mode)
                ),
                "累计总 Token": results_df["cumulative_total_tokens"].map(
                    lambda value: format_count(float(value), unit_mode=unit_mode)
                ),
                "Token 成本/日": results_df["daily_total_cost_usd"].map(format_currency),
                "Token 累计成本": results_df["cumulative_total_cost_usd"].map(format_currency),
                "100 句/用户成本/日": results_df["estimated_user_scale_cost_usd"].map(format_currency),
            }
        )
    return pd.DataFrame(table_data)


def render_curve_preview(
    *,
    title: str,
    curve_points: list[tuple[int, float]],
    preview_max_day: int,
    value_label: str,
    color: str,
) -> None:
    preview_df = pd.DataFrame(
        {
            "记忆年龄": list(range(preview_max_day + 1)),
        }
    )
    preview_df["百分比"] = preview_df["记忆年龄"].map(
        lambda day: round(interpolate_curve_ratio(age_days=int(day), curve_points=curve_points) * 100, 2)
    )
    chart = (
        alt.Chart(preview_df)
        .mark_line(color=color, strokeWidth=3)
        .encode(
            x=alt.X("记忆年龄:Q", axis=alt.Axis(format=".0f", tickMinStep=1), title="记忆年龄（天）"),
            y=alt.Y("百分比:Q", axis=alt.Axis(format=".1f"), title=value_label),
            tooltip=[
                alt.Tooltip("记忆年龄:Q", title="记忆年龄", format=".0f"),
                alt.Tooltip("百分比:Q", title=value_label, format=".2f"),
            ],
        )
        .properties(height=260)
    )
    st.caption(title)
    st.altair_chart(chart, use_container_width=True)


def build_daily_simulation(
    *,
    simulation_days: int,
    daily_total_messages: float,
    daily_new_sessions: float,
    daily_message_growth_rate: float,
    facts_per_message: float,
    fact_to_retained_ratio: float,
    delete_compress_curve_points: list[tuple[int, float]],
    hot_retention_curve_points: list[tuple[int, float]],
    initial_total_memories: float,
    initial_hot_memories: float,
    memory_eligible_session_ratio: float = DEFAULT_MEMORY_ELIGIBLE_SESSION_RATIO,
    memory_eligible_message_ratio: float = DEFAULT_MEMORY_ELIGIBLE_MESSAGE_RATIO,
    session_retention_5m: float = DEFAULT_SESSION_RETENTION_5M,
    session_retention_10m: float = DEFAULT_SESSION_RETENTION_10M,
    session_retention_30m: float = DEFAULT_SESSION_RETENTION_30M,
    session_retention_1h: float = DEFAULT_SESSION_RETENTION_1H,
    avg_session_duration_minutes: float = DEFAULT_AVG_SESSION_DURATION_MINUTES,
    p20_session_duration_minutes: float = DEFAULT_P20_SESSION_DURATION_MINUTES,
    p50_session_duration_minutes: float = DEFAULT_P50_SESSION_DURATION_MINUTES,
    p70_session_duration_minutes: float = DEFAULT_P70_SESSION_DURATION_MINUTES,
    p90_session_duration_minutes: float = DEFAULT_P90_SESSION_DURATION_MINUTES,
    p99_session_duration_minutes: float = DEFAULT_P99_SESSION_DURATION_MINUTES,
    avg_messages_per_session: float = DEFAULT_AVG_MESSAGES_PER_SESSION,
    p20_messages_per_session: float = DEFAULT_P20_MESSAGES_PER_SESSION,
    p50_messages_per_session: float = DEFAULT_P50_MESSAGES_PER_SESSION,
    p70_messages_per_session: float = DEFAULT_P70_MESSAGES_PER_SESSION,
    p90_messages_per_session: float = DEFAULT_P90_MESSAGES_PER_SESSION,
    p99_messages_per_session: float = DEFAULT_P99_MESSAGES_PER_SESSION,
    avg_messages_per_minute: float = DEFAULT_AVG_MESSAGES_PER_MINUTE,
    p20_messages_per_minute: float = DEFAULT_P20_MESSAGES_PER_MINUTE,
    p50_messages_per_minute: float = DEFAULT_P50_MESSAGES_PER_MINUTE,
    p70_messages_per_minute: float = DEFAULT_P70_MESSAGES_PER_MINUTE,
    p90_messages_per_minute: float = DEFAULT_P90_MESSAGES_PER_MINUTE,
    p99_messages_per_minute: float = DEFAULT_P99_MESSAGES_PER_MINUTE,
) -> pd.DataFrame:
    """按天滚动模拟记忆总量、热存量和冷存量。

    新增 session 级字段：
    - session_retention_5m/10m/30m/1h: session 留存率
    - session 时长 / 消息数 / 发送频率：avg / p20 / p50 / p70 / p90 / p99
    - 用户决策点：记忆总结只在单个 session 内累计到 20 条总消息后才触发，
      因此记忆存量按可进入记忆系统的消息占比缩放，而不是直接按全部消息量外推。
    """

    rows: list[dict[str, float | int]] = []
    conversation_cohorts: list[dict[str, float | int]] = []
    legacy_hot_memories = float(initial_hot_memories)
    legacy_cold_memories = max(float(initial_total_memories) - legacy_hot_memories, 0.0)
    hot_memory_start = legacy_hot_memories
    cold_memory_start = legacy_cold_memories
    cumulative_new_retained = 0.0
    cumulative_deleted_or_compressed = 0.0
    cumulative_hot_to_cold = 0.0
    legacy_delete_rate = delete_compress_curve_points[-1][1]

    for day in range(1, simulation_days + 1):
        daily_messages = daily_total_messages * ((1 + daily_message_growth_rate) ** (day - 1))
        daily_sessions = daily_new_sessions * ((1 + daily_message_growth_rate) ** (day - 1))
        memory_eligible_sessions = daily_sessions * memory_eligible_session_ratio
        memory_eligible_messages = daily_messages * memory_eligible_message_ratio
        avg_messages_per_new_session = (daily_messages / daily_sessions) if daily_sessions > 0 else 0.0
        avg_messages_per_eligible_session = (
            memory_eligible_messages / memory_eligible_sessions if memory_eligible_sessions > 0 else 0.0
        )
        extracted_facts = memory_eligible_messages * facts_per_message
        new_retained_memories = extracted_facts * fact_to_retained_ratio

        start_total_memories = hot_memory_start + cold_memory_start
        deleted_or_compressed = 0.0
        hot_memory_end = 0.0
        cold_memory_end = 0.0
        hot_to_cold = 0.0

        if legacy_hot_memories > 0 or legacy_cold_memories > 0:
            legacy_total_before_delete = legacy_hot_memories + legacy_cold_memories
            deleted_or_compressed += legacy_total_before_delete * legacy_delete_rate
            legacy_hot_memories = legacy_hot_memories * (1 - legacy_delete_rate)
            legacy_cold_memories = legacy_cold_memories * (1 - legacy_delete_rate)
            hot_memory_end += legacy_hot_memories
            cold_memory_end += legacy_cold_memories

        for cohort in conversation_cohorts:
            created_day = int(cohort["created_day"])
            age_days = day - created_day
            previous_age_days = max(age_days - 1, 0)
            previous_total_memories = float(cohort["current_total_memories"])
            delete_rate = interpolate_curve_ratio(age_days=age_days, curve_points=delete_compress_curve_points)
            current_total_memories = previous_total_memories * (1 - delete_rate)
            cohort["current_total_memories"] = current_total_memories
            deleted_or_compressed += previous_total_memories * delete_rate

            hot_ratio_today = interpolate_curve_ratio(age_days=age_days, curve_points=hot_retention_curve_points)
            hot_ratio_yesterday = interpolate_curve_ratio(
                age_days=previous_age_days,
                curve_points=hot_retention_curve_points,
            )
            hot_memory_end += current_total_memories * hot_ratio_today
            cold_memory_end += current_total_memories * (1 - hot_ratio_today)
            hot_to_cold += current_total_memories * max(hot_ratio_yesterday - hot_ratio_today, 0.0)

        hot_memory_end += new_retained_memories
        total_memory_end = hot_memory_end + cold_memory_end

        cumulative_new_retained += new_retained_memories
        cumulative_deleted_or_compressed += deleted_or_compressed
        cumulative_hot_to_cold += hot_to_cold

        rows.append(
            {
                "day": day,
                "daily_messages": daily_messages,
                "daily_new_sessions": daily_sessions,
                "memory_eligible_sessions": memory_eligible_sessions,
                "memory_eligible_session_ratio": memory_eligible_session_ratio,
                "memory_eligible_messages": memory_eligible_messages,
                "memory_eligible_message_ratio": memory_eligible_message_ratio,
                "avg_messages_per_new_session": avg_messages_per_new_session,
                "avg_messages_per_eligible_session": avg_messages_per_eligible_session,
                "extracted_facts": extracted_facts,
                "new_retained_memories": new_retained_memories,
                "deleted_or_compressed": deleted_or_compressed,
                "hot_to_cold": hot_to_cold,
                "hot_memory_start": hot_memory_start,
                "cold_memory_start": cold_memory_start,
                "total_memory_start": start_total_memories,
                "hot_memory_end": hot_memory_end,
                "cold_memory_end": cold_memory_end,
                "total_memory_end": total_memory_end,
                "hot_ratio_end": (hot_memory_end / total_memory_end) if total_memory_end > 0 else 0.0,
                # Session 级新增字段
                "session_retention_5m": session_retention_5m,
                "session_retention_10m": session_retention_10m,
                "session_retention_30m": session_retention_30m,
                "session_retention_1h": session_retention_1h,
                "avg_session_duration_minutes": avg_session_duration_minutes,
                "p20_session_duration_minutes": p20_session_duration_minutes,
                "p50_session_duration_minutes": p50_session_duration_minutes,
                "p70_session_duration_minutes": p70_session_duration_minutes,
                "p90_session_duration_minutes": p90_session_duration_minutes,
                "p99_session_duration_minutes": p99_session_duration_minutes,
                "avg_messages_per_session": avg_messages_per_session,
                "p20_messages_per_session": p20_messages_per_session,
                "p50_messages_per_session": p50_messages_per_session,
                "p70_messages_per_session": p70_messages_per_session,
                "p90_messages_per_session": p90_messages_per_session,
                "p99_messages_per_session": p99_messages_per_session,
                "avg_messages_per_minute": avg_messages_per_minute,
                "p20_messages_per_minute": p20_messages_per_minute,
                "p50_messages_per_minute": p50_messages_per_minute,
                "p70_messages_per_minute": p70_messages_per_minute,
                "p90_messages_per_minute": p90_messages_per_minute,
                "p99_messages_per_minute": p99_messages_per_minute,
                "cumulative_new_retained": cumulative_new_retained,
                "cumulative_deleted_or_compressed": cumulative_deleted_or_compressed,
                "cumulative_hot_to_cold": cumulative_hot_to_cold,
            }
        )

        conversation_cohorts.append(
            {
                "created_day": day,
                "current_total_memories": new_retained_memories,
            }
        )
        hot_memory_start = hot_memory_end
        cold_memory_start = cold_memory_end

    return pd.DataFrame(rows)


def format_currency(value: float) -> str:
    if abs(value) >= 1:
        return f"${value:,.2f}"
    if abs(value) >= 0.01:
        return f"${value:,.4f}"
    return f"${value:,.6f}"


def render_parameter_help() -> None:
    with st.expander("参数含义", expanded=False):
        st.markdown(
            """
            - `活跃用户数 / 每天新用户数 / 每天总消息量`：业务规模输入；当前新用户数只做展示，不单独拆分群。
            - `每条消息产出事实数`：消息到事实的提取强度。
            - `事实保留为记忆的比例`：事实经过更新、合并后，最终保留为记忆的比例。
            - `每天新Session数`：用于估算每天会有多少新的对话单元出现，默认值取同事导出的最近 7 天均值。
            - `可进入记忆Session占比 / 可进入记忆消息占比`：用于表达“单个 session 内累计到 20 条总消息才触发记忆总结”的入口过滤效果。
            - `Token 消耗估算`：页面会从 `outputs/memory_simulator/runs` 自动读取最新完成的 `chaiting_model175 + v3.3.2 + update_v3 + gpt-oss-120b-v5 + window_20` run，并直接使用其真实 usage 平均值。
            - `Token 价格估算`：支持配置输入价格、输出价格和缓存比例；缓存命中的输入 token 按输入单价的 `0.1x` 计费。
            - `用户量级成本`：固定按 `20 句 = 1 chunk`、`单用户 100 句`、`单用户成本 $0.003` 折算。
            - `删除/压缩曲线`：按记忆年龄定义每天会被删除或压缩掉的比例。
            - `对话级热存曲线`：按记忆年龄定义还留在热层的比例，默认直接使用你提供的对话级整体留存 `第0天~第18天`。
            - `初始总记忆量 / 初始热存量`：系统不是冷启动时，可直接带入已有存量。
            - `Session Retention`：从 `outputs/debug/session_stats_result.json` 自动加载，用于推导热存占比的替代口径。
            """
        )

    with st.expander("模型口径", expanded=False):
        st.markdown(
            """
            - 当天新增记忆先全部进入热存。
            - 删除/压缩从次日开始生效，因此第 `0` 天删除率固定为 `0%`。
            - 对话级热存曲线也是按记忆年龄生效，因此第 `0` 天热存占比固定为 `100%`。
            - 记忆存量主模型仍由 `每天总消息量` 驱动，但事实提取和记忆新增只对“可进入记忆系统的有效消息量”生效。
            - 当前“可进入记忆系统”的默认口径是：单个 session 内用户+顾问累计达到 `20` 条消息，才会触发记忆总结。
            - Token 估算不再做 fact/update 线性拟合，而是直接沿用最新 `window_20` 实验里每个 chunk 的平均输入/输出 token。
            - "可被 cache 的输入" 直接读取该 run 的 `prompt_tokens_details.cached_tokens` 平均值；如果真实 usage 为 0，页面就显示 0。
            - 删除/压缩和热存分层都支持两种设置方式：快速设置或曲线设置。
            - 超过最后一个锚点后，当前版本沿用最后一档比例，不做额外外推。
            - 初始热存量和初始冷存量缺少年龄分布，当前版本默认只继续承受删除/压缩，不重新套用对话热存曲线。
            """
        )

def main() -> None:
    st.set_page_config(page_title="记忆存储量级估算器", layout="wide")
    token_profile = build_token_estimation_profile(str(DEFAULT_TOKEN_SAMPLE_RUNS_DIR))

    header_cols = st.columns([6, 2])
    with header_cols[0]:
        st.title("记忆存储量级估算器")
        st.caption("第一版统一平均模型：估算总记忆量、向量库热存量、冷存量，并追加 fact/update 两步的 token 消耗估算。")
    with header_cols[1]:
        display_unit_mode = st.selectbox("展示单位", options=[UNIT_MODE_RAW, UNIT_MODE_COMPACT], index=1)

    st.caption("默认对话级热存曲线直接使用你提供的对话级整体留存第 0 天到第 18 天；Token 部分自动读取最新完成的 `window_20` 真实 run 做平均 usage 投影。")

    with st.expander("参数设置", expanded=False):
        basic_tab, delete_tab, hot_tab = st.tabs(["基础参数", "删除/压缩曲线", "对话级热存曲线"])

        with basic_tab:
            st.caption(
                "口径说明：当前仍以 `每天总消息量` 为主驱动估算最终记忆存量；"
                "`每天新 Session 数` 和可进入记忆系统占比用于修正入口流量，不单独替代消息主模型。"
            )
            row1 = st.columns(4)
            simulation_days = int(row1[0].number_input("模拟天数", min_value=1, value=DEFAULT_SIMULATION_DAYS, step=30))
            dau = int(row1[1].number_input("活跃用户数", min_value=1, value=DEFAULT_DAU, step=1_000))
            new_users_per_day = int(
                row1[2].number_input("每天新用户数", min_value=0, value=DEFAULT_NEW_USERS_PER_DAY, step=1_000)
            )
            daily_total_messages = float(
                row1[3].number_input(
                    "每天总消息量",
                    min_value=0.0,
                    value=float(DEFAULT_DAILY_TOTAL_MESSAGES),
                    step=100_000.0,
                    format="%.0f",
                )
            )

            row2 = st.columns(4)
            daily_message_growth_percent = float(
                row2[0].number_input(
                    "日消息增长率 (%)",
                    min_value=-99.0,
                    max_value=1_000.0,
                    value=DEFAULT_DAILY_MESSAGE_GROWTH_PERCENT,
                    step=0.1,
                    format="%.2f",
                )
            )
            facts_per_message = float(
                row2[1].number_input(
                    "每条消息产出事实数",
                    min_value=0.0,
                    value=DEFAULT_FACTS_PER_MESSAGE,
                    step=0.01,
                    format="%.4f",
                )
            )
            fact_to_retained_percent = float(
                row2[2].number_input(
                    "事实保留为记忆的比例 (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=DEFAULT_FACT_TO_RETAINED_PERCENT,
                    step=0.1,
                    format="%.2f",
                )
            )
            initial_total_memories = float(
                row2[3].number_input(
                    "初始总记忆量",
                    min_value=0.0,
                    value=float(DEFAULT_INITIAL_TOTAL_MEMORIES),
                    step=100_000.0,
                    format="%.0f",
                )
            )

            row3 = st.columns(4)
            initial_hot_memories = float(
                row3[0].number_input(
                    "初始热存量",
                    min_value=0.0,
                    value=float(DEFAULT_INITIAL_HOT_MEMORIES),
                    step=100_000.0,
                    format="%.0f",
                )
            )
            # 用户决策点：每天新 Session 默认值取自同事导出的 2026-04-01 ~ 2026-04-07 七天平均值，
            # 当前先作为页面默认输入，避免把只在本次讨论里出现的外部数据源硬编码成新的仓库入口。
            daily_new_sessions = float(
                row3[1].number_input(
                    "每天新Session数",
                    min_value=0.0,
                    value=DEFAULT_DAILY_NEW_SESSIONS,
                    step=10_000.0,
                    format="%.0f",
                )
            )
            # 用户决策点：记忆总结按单个 session 内“用户+顾问累计 20 条消息”触发，
            # 因此页面同时保留 Session 进入占比和消息进入占比两个独立输入。
            memory_eligible_session_percent = float(
                row3[2].number_input(
                    "可进入记忆Session占比 (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=DEFAULT_MEMORY_ELIGIBLE_SESSION_RATIO * 100,
                    step=0.1,
                    format="%.2f",
                )
            )
            memory_eligible_message_percent = float(
                row3[3].number_input(
                    "可进入记忆消息占比 (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=DEFAULT_MEMORY_ELIGIBLE_MESSAGE_RATIO * 100,
                    step=0.1,
                    format="%.2f",
                )
            )

            row4 = st.columns(4)
            input_token_price_per_1m_usd = float(
                row4[0].number_input(
                    "输入价格 (USD / 1M tokens)",
                    min_value=0.0,
                    value=DEFAULT_INPUT_TOKEN_PRICE_PER_1M_USD,
                    step=0.01,
                    format="%.4f",
                )
            )
            output_token_price_per_1m_usd = float(
                row4[1].number_input(
                    "输出价格 (USD / 1M tokens)",
                    min_value=0.0,
                    value=DEFAULT_OUTPUT_TOKEN_PRICE_PER_1M_USD,
                    step=0.01,
                    format="%.4f",
                )
            )
            cache_ratio = float(
                row4[2].number_input(
                    "缓存比例",
                    min_value=0.0,
                    max_value=1.0,
                    value=DEFAULT_CACHE_RATIO,
                    step=0.01,
                    format="%.4f",
                )
            )
            row4[3].caption(
                f"缓存命中的输入 Token 按输入单价的 {DEFAULT_CACHED_INPUT_PRICE_MULTIPLIER:.1f} 倍计费。"
            )

            row5 = st.columns(4)
            row5[0].caption("删除/压缩和对话热存都支持快速设置与曲线设置。")
            row5[1].caption("页面右上角可以切换数值展示单位。")
            row5[2].caption("Session 占比控制会有多少新 Session 进入记忆系统。")
            row5[3].caption("消息占比控制最终有多少消息真正参与事实提取与记忆沉淀。")

        with delete_tab:
            delete_mode = st.radio(
                "删除/压缩设置方式",
                options=[SETTING_MODE_QUICK, SETTING_MODE_CURVE],
                index=0,
                horizontal=True,
                key="delete_curve_mode",
            )
            if delete_mode == SETTING_MODE_QUICK:
                st.caption("快速设置会自动生成一条按记忆年龄递减的删除/压缩曲线。")
                delete_cols = st.columns(6)
                delete_day1 = float(delete_cols[0].number_input("第 1 天 (%)", min_value=0.0, max_value=100.0, value=10.0, step=0.1, format="%.2f"))
                delete_day3 = float(delete_cols[1].number_input("第 3 天 (%)", min_value=0.0, max_value=100.0, value=8.0, step=0.1, format="%.2f"))
                delete_day7 = float(delete_cols[2].number_input("第 7 天 (%)", min_value=0.0, max_value=100.0, value=5.0, step=0.1, format="%.2f"))
                delete_day14 = float(delete_cols[3].number_input("第 14 天 (%)", min_value=0.0, max_value=100.0, value=3.0, step=0.1, format="%.2f"))
                delete_day30 = float(delete_cols[4].number_input("第 30 天 (%)", min_value=0.0, max_value=100.0, value=1.0, step=0.1, format="%.2f"))
                delete_day60 = float(delete_cols[5].number_input("第 60 天 (%)", min_value=0.0, max_value=100.0, value=0.2, step=0.1, format="%.2f"))
                delete_compress_curve_points = build_ratio_curve_points_from_percent_points(
                    percent_points=[
                        (0, 0.0),
                        (1, delete_day1),
                        (3, delete_day3),
                        (7, delete_day7),
                        (14, delete_day14),
                        (30, delete_day30),
                        (60, delete_day60),
                    ],
                    force_day0_percent=0.0,
                )
            else:
                st.caption("可直接编辑年龄点；第 0 天会被固定为 0%。")
                delete_editor = st.data_editor(
                    pd.DataFrame(
                        DEFAULT_DELETE_COMPRESS_CURVE_PERCENT_POINTS,
                        columns=["记忆年龄（天）", "删除/压缩率（%）"],
                    ),
                    use_container_width=True,
                    hide_index=True,
                    num_rows="dynamic",
                    key="delete_curve_editor",
                    column_config={
                        "记忆年龄（天）": st.column_config.NumberColumn(min_value=0, step=1, format="%d"),
                        "删除/压缩率（%）": st.column_config.NumberColumn(min_value=0.0, max_value=100.0, step=0.1, format="%.2f"),
                    },
                )
                delete_compress_curve_points = build_ratio_curve_points_from_editor(
                    frame=delete_editor,
                    day_column="记忆年龄（天）",
                    value_column="删除/压缩率（%）",
                    force_day0_percent=0.0,
                )

            render_curve_preview(
                title="删除/压缩曲线预览",
                curve_points=delete_compress_curve_points,
                preview_max_day=max(30, min(simulation_days, 90)),
                value_label="删除/压缩率 (%)",
                color="#ef4444",
            )

        with hot_tab:
            hot_mode = st.radio(
                "对话级热存设置方式",
                options=[SETTING_MODE_QUICK, SETTING_MODE_CURVE],
                index=0,
                horizontal=True,
                key="hot_curve_mode",
            )
            if hot_mode == SETTING_MODE_QUICK:
                st.caption("快速设置会自动生成一条按记忆年龄递减的对话级热存曲线。")
                hot_cols = st.columns(6)
                hot_day1 = float(hot_cols[0].number_input("第 1 天 (%)", min_value=0.0, max_value=100.0, value=15.1, step=0.1, format="%.2f"))
                hot_day3 = float(hot_cols[1].number_input("第 3 天 (%)", min_value=0.0, max_value=100.0, value=3.6, step=0.1, format="%.2f"))
                hot_day7 = float(hot_cols[2].number_input("第 7 天 (%)", min_value=0.0, max_value=100.0, value=1.3, step=0.1, format="%.2f"))
                hot_day10 = float(hot_cols[3].number_input("第 10 天 (%)", min_value=0.0, max_value=100.0, value=0.8, step=0.1, format="%.2f"))
                hot_day14 = float(hot_cols[4].number_input("第 14 天 (%)", min_value=0.0, max_value=100.0, value=0.6, step=0.1, format="%.2f"))
                hot_day18 = float(hot_cols[5].number_input("第 18 天 (%)", min_value=0.0, max_value=100.0, value=0.0, step=0.1, format="%.2f"))
                hot_retention_curve_points = build_ratio_curve_points_from_percent_points(
                    percent_points=[
                        (0, 100.0),
                        (1, hot_day1),
                        (3, hot_day3),
                        (7, hot_day7),
                        (10, hot_day10),
                        (14, hot_day14),
                        (18, hot_day18),
                    ],
                    force_day0_percent=100.0,
                )
            else:
                st.caption("默认曲线完整使用你给的对话级整体留存第 0 天到第 18 天原始值；第 0 天会被固定为 100%。")
                hot_editor = st.data_editor(
                    pd.DataFrame(
                        DEFAULT_CONVERSATION_HOT_CURVE_PERCENT_POINTS,
                        columns=["记忆年龄（天）", "热存保留率（%）"],
                    ),
                    use_container_width=True,
                    hide_index=True,
                    num_rows="dynamic",
                    key="hot_curve_editor",
                    column_config={
                        "记忆年龄（天）": st.column_config.NumberColumn(min_value=0, step=1, format="%d"),
                        "热存保留率（%）": st.column_config.NumberColumn(min_value=0.0, max_value=100.0, step=0.1, format="%.2f"),
                    },
                )
                hot_retention_curve_points = build_ratio_curve_points_from_editor(
                    frame=hot_editor,
                    day_column="记忆年龄（天）",
                    value_column="热存保留率（%）",
                    force_day0_percent=100.0,
                )

            st.caption("注意：默认原始数据里第 16 天到第 18 天有局部波动，当前版本按原值使用，不做单调化处理。")
            render_curve_preview(
                title="对话级热存曲线预览",
                curve_points=hot_retention_curve_points,
                preview_max_day=max(18, min(simulation_days, 60)),
                value_label="热存保留率 (%)",
                color="#2563eb",
            )

    if initial_hot_memories > initial_total_memories:
        st.error("初始热存量不能大于初始总记忆量。")
        return

    if dau > 0 and new_users_per_day > dau:
        st.warning("每天新用户数大于活跃用户数，当前先按输入展示；建议后续再核对口径。")

    daily_message_growth_rate = daily_message_growth_percent / 100
    fact_to_retained_ratio = fact_to_retained_percent / 100
    memory_eligible_session_ratio = memory_eligible_session_percent / 100
    memory_eligible_message_ratio = memory_eligible_message_percent / 100

    # 加载 session retention 默认值
    session_retention_defaults = load_session_retention_defaults()

    results_df = build_daily_simulation(
        simulation_days=simulation_days,
        daily_total_messages=daily_total_messages,
        daily_new_sessions=daily_new_sessions,
        daily_message_growth_rate=daily_message_growth_rate,
        facts_per_message=facts_per_message,
        fact_to_retained_ratio=fact_to_retained_ratio,
        delete_compress_curve_points=delete_compress_curve_points,
        hot_retention_curve_points=hot_retention_curve_points,
        initial_total_memories=initial_total_memories,
        initial_hot_memories=initial_hot_memories,
        memory_eligible_session_ratio=memory_eligible_session_ratio,
        memory_eligible_message_ratio=memory_eligible_message_ratio,
        session_retention_5m=session_retention_defaults["session_retention_5m"],
        session_retention_10m=session_retention_defaults["session_retention_10m"],
        session_retention_30m=session_retention_defaults["session_retention_30m"],
        session_retention_1h=session_retention_defaults["session_retention_1h"],
        avg_session_duration_minutes=session_retention_defaults["avg_session_duration_minutes"],
        p20_session_duration_minutes=session_retention_defaults["p20_session_duration_minutes"],
        p50_session_duration_minutes=session_retention_defaults["p50_session_duration_minutes"],
        p70_session_duration_minutes=session_retention_defaults["p70_session_duration_minutes"],
        p90_session_duration_minutes=session_retention_defaults["p90_session_duration_minutes"],
        p99_session_duration_minutes=session_retention_defaults["p99_session_duration_minutes"],
        avg_messages_per_session=session_retention_defaults["avg_messages_per_session"],
        p20_messages_per_session=session_retention_defaults["p20_messages_per_session"],
        p50_messages_per_session=session_retention_defaults["p50_messages_per_session"],
        p70_messages_per_session=session_retention_defaults["p70_messages_per_session"],
        p90_messages_per_session=session_retention_defaults["p90_messages_per_session"],
        p99_messages_per_session=session_retention_defaults["p99_messages_per_session"],
        avg_messages_per_minute=session_retention_defaults["avg_messages_per_minute"],
        p20_messages_per_minute=session_retention_defaults["p20_messages_per_minute"],
        p50_messages_per_minute=session_retention_defaults["p50_messages_per_minute"],
        p70_messages_per_minute=session_retention_defaults["p70_messages_per_minute"],
        p90_messages_per_minute=session_retention_defaults["p90_messages_per_minute"],
        p99_messages_per_minute=session_retention_defaults["p99_messages_per_minute"],
    )
    if token_profile is not None:
        results_df = append_token_estimates(
            results_df=results_df,
            token_profile=token_profile,
            input_token_price_per_1m_usd=input_token_price_per_1m_usd,
            output_token_price_per_1m_usd=output_token_price_per_1m_usd,
            cache_ratio=cache_ratio,
        )
    final_row = results_df.iloc[-1]

    messages_per_dau = daily_total_messages / dau if dau > 0 else 0.0
    avg_messages_per_new_session = daily_total_messages / daily_new_sessions if daily_new_sessions > 0 else 0.0
    retained_per_message = facts_per_message * fact_to_retained_ratio
    new_user_share = (new_users_per_day / dau) if dau > 0 else 0.0

    context_cols = st.columns(4)
    context_cols[0].metric("人均日消息量", f"{messages_per_dau:.2f}")
    context_cols[1].metric("新用户占活跃用户比例", format_percent(new_user_share))
    context_cols[2].metric("平均每个新Session消息数", f"{avg_messages_per_new_session:.2f}")
    context_cols[3].metric("每条有效消息最终留存记忆数", f"{retained_per_message:.4f}")

    memory_gate_cols = st.columns(4)
    memory_gate_cols[0].metric("每天新Session数", format_count(daily_new_sessions, unit_mode=display_unit_mode))
    memory_gate_cols[1].metric("可进入记忆Session占比", format_percent(memory_eligible_session_ratio))
    memory_gate_cols[2].metric("可进入记忆消息占比", format_percent(memory_eligible_message_ratio))
    memory_gate_cols[3].metric(
        "第 1 天新增留存记忆量",
        format_count(results_df.iloc[0]["new_retained_memories"], unit_mode=display_unit_mode),
    )
    st.caption("记忆系统入口口径：默认按单个 session 内用户+顾问累计达到 20 条消息后，才开始触发记忆总结。")

    summary_cols = st.columns(4)
    summary_cols[0].metric(
        f"第 {simulation_days} 天总记忆量",
        format_count(final_row["total_memory_end"], unit_mode=display_unit_mode),
    )
    summary_cols[1].metric(
        f"第 {simulation_days} 天热存量",
        format_count(final_row["hot_memory_end"], unit_mode=display_unit_mode),
    )
    summary_cols[2].metric(
        f"第 {simulation_days} 天冷存量",
        format_count(final_row["cold_memory_end"], unit_mode=display_unit_mode),
    )
    summary_cols[3].metric(f"第 {simulation_days} 天热存占比", format_percent(float(final_row["hot_ratio_end"])))

    st.subheader("Token 消耗估算")
    if token_profile is None:
        st.warning(
            "未在 `outputs/memory_simulator/runs` 中找到可用的 `chaiting_model175 + v3.3.2 + update_v3 + gpt-oss-120b-v5 + window_20` run，当前页面仅展示记忆量估算。"
        )
    else:
        sample_cols = st.columns(4)
        sample_cols[0].metric("样本 Run", token_profile["selected_run_file"])
        sample_cols[1].metric("总 Round 数", format_count(float(token_profile["sample_round_count"]), unit_mode=display_unit_mode))
        sample_cols[2].metric(
            "成功 Usage Round 数",
            format_count(float(token_profile["usable_round_count"]), unit_mode=display_unit_mode),
        )
        sample_cols[3].metric(
            "窗口大小",
            f"{int(token_profile['window_size'])} message/chunk",
        )

        with st.expander("Token 样本口径", expanded=False):
            st.markdown(
                f"""
                - 样本来源：`{token_profile['selected_run_file']}`
                - 生成时间：`{token_profile['generated_at']}`
                - 结果文件：`{token_profile['selected_results_file']}`
                - 样本筛选：`input_file` 包含 `{DEFAULT_TOKEN_SAMPLE_INPUT_KEYWORD}`，并且 `fact={DEFAULT_TOKEN_SAMPLE_FACT_NAME}`、`update={DEFAULT_TOKEN_SAMPLE_UPDATE_NAME}`、`model={DEFAULT_TOKEN_SAMPLE_MODEL_NAME}`、`window={DEFAULT_TOKEN_SAMPLE_WINDOW_SIZE}`
                - 每个 chunk 平均输入 Token：`{token_profile['avg_prompt_tokens_per_chunk']:.2f}`
                - 每个 chunk 平均输出 Token：`{token_profile['avg_completion_tokens_per_chunk']:.2f}`
                - 每个 chunk 平均总 Token：`{token_profile['avg_total_tokens_per_chunk']:.2f}`
                - 样本 Cache 输入占比：`{format_percent(float(token_profile['cache_ratio']))}`
                - 错误率：`{format_percent(float(token_profile['error_ratio']))}`
                - 计费输入价格：`${input_token_price_per_1m_usd}/1M token`
                - 计费输出价格：`${output_token_price_per_1m_usd}/1M token`
                - 计费缓存比例：`{cache_ratio:.4f}`；命中的输入 Token 按输入单价的 `{DEFAULT_CACHED_INPUT_PRICE_MULTIPLIER:.1f}x` 计费
                - 用户口径：`{DEFAULT_USER_MESSAGES_PER_CHUNK}` 句 = 1 chunk；单用户 `{DEFAULT_USER_MESSAGES_PER_USER}` 句；单用户成本 `${DEFAULT_USER_COST_USD}`
                """
            )
            st.caption("说明：这里直接使用该 run 的真实 usage 平均值做投影，不再沿用旧的 fact/update 拟合系数。")

        day1_row = results_df.iloc[0]
        token_cost_gap_ratio = (
            float(day1_row["daily_total_cost_usd"]) / float(day1_row["estimated_user_scale_cost_usd"])
            if float(day1_row["estimated_user_scale_cost_usd"]) > 0
            else 0.0
        )

        st.markdown("**Token 口径**")
        st.caption("这一组全部是按最新 `window_20` 真实 run 的平均 usage，再乘输入/输出单价得到的成本。")

        token_structure_cols = st.columns(4)
        token_structure_cols[0].metric(
            "第 1 天总输入 Token",
            format_count(float(day1_row["total_input_tokens"]), unit_mode=display_unit_mode),
        )
        token_structure_cols[1].metric(
            "第 1 天总输出 Token",
            format_count(float(day1_row["total_output_tokens"]), unit_mode=display_unit_mode),
        )
        token_structure_cols[2].metric(
            "第 1 天总 Token",
            format_count(float(day1_row["daily_total_tokens"]), unit_mode=display_unit_mode),
        )
        token_structure_cols[3].metric(
            "第 1 天可 Cache 输入占比",
            format_percent(float(day1_row["cacheable_input_ratio"])),
        )

        token_day_cost_cols = st.columns(4)
        token_day_cost_cols[0].metric(
            "第 1 天输入成本",
            format_currency(float(day1_row["input_token_cost_usd"])),
        )
        token_day_cost_cols[1].metric(
            "第 1 天输出成本",
            format_currency(float(day1_row["output_token_cost_usd"])),
        )
        token_day_cost_cols[2].metric(
            "第 1 天总 Token 成本",
            format_currency(float(day1_row["daily_total_cost_usd"])),
        )
        token_day_cost_cols[3].metric(
            f"第 {simulation_days} 天当日 Token 成本",
            format_currency(float(final_row["daily_total_cost_usd"])),
        )

        token_total_cols = st.columns(2)
        token_total_cols[0].metric(
            "累计总 Token",
            format_count(float(final_row["cumulative_total_tokens"]), unit_mode=display_unit_mode),
        )
        token_total_cols[1].metric(
            "累计 Token 成本",
            format_currency(float(final_row["cumulative_total_cost_usd"])),
        )

        st.markdown("**用户经验口径**")
        st.caption("这一组完全按你给定的经验规则计算：20 句 = 1 chunk，100 句 = 1 用户，单用户成本 $0.003。当前也只按可进入记忆系统的有效消息量折算。")

        user_cost_cols = st.columns(4)
        user_cost_cols[0].metric(
            "第 1 天折算 Chunk 数",
            format_count(float(day1_row["estimated_chunk_count"]), unit_mode=display_unit_mode),
        )
        user_cost_cols[1].metric(
            "第 1 天折算用户数",
            format_count(float(day1_row["estimated_user_count_at_100_messages"]), unit_mode=display_unit_mode),
        )
        user_cost_cols[2].metric(
            "第 1 天用户经验成本",
            format_currency(float(day1_row["estimated_user_scale_cost_usd"])),
        )
        user_cost_cols[3].metric(
            "按当前 DAU 折算日成本",
            format_currency(float(dau) * DEFAULT_USER_COST_USD),
        )

        user_rule_cols = st.columns(1)
        user_rule_cols[0].metric(
            "单用户 100 句成本",
            format_currency(DEFAULT_USER_COST_USD),
        )

        st.markdown("**口径对比**")
        st.caption("这一组专门用来对比两种日成本，避免把 token 成本和用户经验成本混在一起看。")

        compare_cols = st.columns(3)
        compare_cols[0].metric(
            "第 1 天 Token 成本",
            format_currency(float(day1_row["daily_total_cost_usd"])),
        )
        compare_cols[1].metric(
            "第 1 天用户经验成本",
            format_currency(float(day1_row["estimated_user_scale_cost_usd"])),
        )
        compare_cols[2].metric(
            "第 1 天口径差异倍数",
            f"{token_cost_gap_ratio:.2f}x",
        )

        st.subheader("Token 趋势")
        render_trend_chart(
            results_df=results_df,
            series_map={
                "total_input_tokens": "当日总输入 Token",
                "total_output_tokens": "当日总输出 Token",
                "daily_total_tokens": "当日总 Token",
            },
            unit_mode=display_unit_mode,
        )

    with st.expander("累计流量指标", expanded=False):
        st.caption("口径说明：`累计删除/压缩量` 是历史累计流失量；`累计热转冷量` 是历史累计从热层迁到冷层的流量，不等于当前冷存量。")
        flow_cols = st.columns(4)
        flow_cols[0].metric(
            "累计新增留存记忆量",
            format_count(final_row["cumulative_new_retained"], unit_mode=display_unit_mode),
        )
        flow_cols[1].metric(
            "累计删除/压缩量",
            format_count(final_row["cumulative_deleted_or_compressed"], unit_mode=display_unit_mode),
        )
        flow_cols[2].metric(
            "累计热转冷量",
            format_count(final_row["cumulative_hot_to_cold"], unit_mode=display_unit_mode),
        )
        flow_cols[3].metric(
            f"第 {simulation_days} 天删除/压缩量",
            format_count(final_row["deleted_or_compressed"], unit_mode=display_unit_mode),
        )

    st.subheader("存量走势")
    render_trend_chart(
        results_df=results_df,
        series_map={
            "cold_memory_end": "日末冷存量",
            "hot_memory_end": "日末热存量",
            "total_memory_end": "日末总记忆量",
        },
        unit_mode=display_unit_mode,
    )

    st.subheader("每日流量与变动")
    render_trend_chart(
        results_df=results_df,
        series_map={
            "memory_eligible_messages": "当日可进入记忆消息量",
            "new_retained_memories": "当日新增留存记忆量",
            "deleted_or_compressed": "当日删除/压缩量",
            "hot_to_cold": "当日热转冷量",
        },
        unit_mode=display_unit_mode,
    )

    st.subheader("记忆系统入口")
    render_trend_chart(
        results_df=results_df,
        series_map={
            "daily_new_sessions": "当日新Session数",
            "memory_eligible_sessions": "当日可进入记忆Session数",
            "memory_eligible_messages": "当日可进入记忆消息量",
        },
        unit_mode=display_unit_mode,
    )

    # Session Retention 展示
    st.subheader("Session 指标")
    with st.expander("Session 指标详情", expanded=True):
        session_source = "从文件加载" if session_retention_defaults["loaded_from_file"] else "使用默认值"
        source_file = session_retention_defaults.get("source_file", "N/A")
        st.caption(f"数据来源: {session_source} | 源文件: {source_file}")
        st.caption("口径说明：Session 时长、消息数、发送频率都只基于用户消息统计，不包含顾问回复。")
        
        # Session retention 指标展示
        retention_cols = st.columns(4)
        retention_cols[0].metric(
            "5分钟留存率",
            format_percent(float(final_row["session_retention_5m"])),
        )
        retention_cols[1].metric(
            "10分钟留存率",
            format_percent(float(final_row["session_retention_10m"])),
        )
        retention_cols[2].metric(
            "30分钟留存率",
            format_percent(float(final_row["session_retention_30m"])),
        )
        retention_cols[3].metric(
            "1小时留存率",
            format_percent(float(final_row["session_retention_1h"])),
        )
        
        st.markdown("**Session 时长（分钟）**")
        duration_cols = st.columns(6)
        duration_cols[0].metric("avg", f"{final_row['avg_session_duration_minutes']:.2f}")
        duration_cols[1].metric("p20", f"{final_row['p20_session_duration_minutes']:.2f}")
        duration_cols[2].metric("p50", f"{final_row['p50_session_duration_minutes']:.2f}")
        duration_cols[3].metric("p70", f"{final_row['p70_session_duration_minutes']:.2f}")
        duration_cols[4].metric("p90", f"{final_row['p90_session_duration_minutes']:.2f}")
        duration_cols[5].metric("p99", f"{final_row['p99_session_duration_minutes']:.2f}")

        st.markdown("**Session 用户消息数**")
        message_cols = st.columns(6)
        message_cols[0].metric("avg", f"{final_row['avg_messages_per_session']:.2f}")
        message_cols[1].metric("p20", f"{final_row['p20_messages_per_session']:.2f}")
        message_cols[2].metric("p50", f"{final_row['p50_messages_per_session']:.2f}")
        message_cols[3].metric("p70", f"{final_row['p70_messages_per_session']:.2f}")
        message_cols[4].metric("p90", f"{final_row['p90_messages_per_session']:.2f}")
        message_cols[5].metric("p99", f"{final_row['p99_messages_per_session']:.2f}")

        st.markdown("**发送频率（消息/分钟）**")
        frequency_cols = st.columns(6)
        frequency_cols[0].metric("avg", f"{final_row['avg_messages_per_minute']:.2f}")
        frequency_cols[1].metric("p20", f"{final_row['p20_messages_per_minute']:.2f}")
        frequency_cols[2].metric("p50", f"{final_row['p50_messages_per_minute']:.2f}")
        frequency_cols[3].metric("p70", f"{final_row['p70_messages_per_minute']:.2f}")
        frequency_cols[4].metric("p90", f"{final_row['p90_messages_per_minute']:.2f}")
        frequency_cols[5].metric("p99", f"{final_row['p99_messages_per_minute']:.2f}")

    st.subheader("每日结果表")
    display_df = build_display_table(results_df=results_df, unit_mode=display_unit_mode)
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    # Session 指标摘要导出
    session_metrics_summary = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": "streamlit_memory_storage_estimator",
        },
        "memory_entry_defaults": {
            "daily_new_sessions": daily_new_sessions,
            "memory_eligible_session_ratio": memory_eligible_session_ratio,
            "memory_eligible_message_ratio": memory_eligible_message_ratio,
            "chunk_trigger_messages": DEFAULT_USER_MESSAGES_PER_CHUNK,
        },
        "session_retention_defaults": {
            "session_retention_5m": session_retention_defaults["session_retention_5m"],
            "session_retention_10m": session_retention_defaults["session_retention_10m"],
            "session_retention_30m": session_retention_defaults["session_retention_30m"],
            "session_retention_1h": session_retention_defaults["session_retention_1h"],
            "avg_session_duration_minutes": session_retention_defaults["avg_session_duration_minutes"],
            "p20_session_duration_minutes": session_retention_defaults["p20_session_duration_minutes"],
            "p50_session_duration_minutes": session_retention_defaults["p50_session_duration_minutes"],
            "p70_session_duration_minutes": session_retention_defaults["p70_session_duration_minutes"],
            "p90_session_duration_minutes": session_retention_defaults["p90_session_duration_minutes"],
            "p99_session_duration_minutes": session_retention_defaults["p99_session_duration_minutes"],
            "avg_messages_per_session": session_retention_defaults["avg_messages_per_session"],
            "p20_messages_per_session": session_retention_defaults["p20_messages_per_session"],
            "p50_messages_per_session": session_retention_defaults["p50_messages_per_session"],
            "p70_messages_per_session": session_retention_defaults["p70_messages_per_session"],
            "p90_messages_per_session": session_retention_defaults["p90_messages_per_session"],
            "p99_messages_per_session": session_retention_defaults["p99_messages_per_session"],
            "avg_messages_per_minute": session_retention_defaults["avg_messages_per_minute"],
            "p20_messages_per_minute": session_retention_defaults["p20_messages_per_minute"],
            "p50_messages_per_minute": session_retention_defaults["p50_messages_per_minute"],
            "p70_messages_per_minute": session_retention_defaults["p70_messages_per_minute"],
            "p90_messages_per_minute": session_retention_defaults["p90_messages_per_minute"],
            "p99_messages_per_minute": session_retention_defaults["p99_messages_per_minute"],
            "loaded_from_file": session_retention_defaults["loaded_from_file"],
            "source_file": session_retention_defaults.get("source_file"),
        },
    }
    
    export_cols = st.columns(2)
    
    # CSV 导出
    csv_content = results_df.to_csv(index=False).encode("utf-8")
    export_cols[0].download_button(
        "下载结果表 (CSV)",
        data=csv_content,
        file_name="memory_storage_estimate.csv",
        mime="text/csv",
    )
    
    # Session 指标 JSON 导出
    session_json_content = json.dumps(session_metrics_summary, ensure_ascii=False, indent=2).encode("utf-8")
    export_cols[1].download_button(
        "下载 Session 指标摘要 (JSON)",
        data=session_json_content,
        file_name="session_metrics_summary.json",
        mime="application/json",
    )

    render_parameter_help()


if __name__ == "__main__":
    main()
