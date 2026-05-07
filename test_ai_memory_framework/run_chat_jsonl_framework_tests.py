#!/usr/bin/env python3
"""
Deprecated: 历史一站式脚本。
推荐入口已经切换为 `run_chat_jsonl_benchmark.py`，服务启动请使用 `scripts/services/*.sh`。

用法示例:
  1. 只解析数据，不执行测试
     python3 run_chat_jsonl_framework_tests.py chat_len_gt_1000_10_users.jsonl --prepare-only

  2. 只测 mem0
     python3 run_chat_jsonl_framework_tests.py chat_len_gt_1000_10_users.jsonl --frameworks mem0

  3. 同时测试 mem0 + EverMemOS，并控制每个用户的输入上限
     python3 run_chat_jsonl_framework_tests.py chat_len_gt_1000_10_users.jsonl \\
       --max-user-turns-per-user 80 --max-pairs-per-user 80

  4. 增加模型变量组，对比 gpt-4o-mini / gpt-5-mini
     python3 run_chat_jsonl_framework_tests.py chat_len_gt_1000_10_users.jsonl \\
       --llm-model-variants gpt-4o-mini gpt-5-mini
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import psycopg2
import requests
from psycopg2 import sql

from src.framework_adapters.evermemos_adapter import EverMemOSAdapter
from src.framework_adapters.mem0_adapter import Mem0Adapter

ROOT = Path(__file__).resolve().parent
EVERMEMOS_DIR = ROOT / "EverMemOS"


def clear_proxy_env() -> None:
    for key in [
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
    ]:
        os.environ.pop(key, None)


def run_with_timeout(fn, timeout_sec: int, *args, **kwargs):
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(fn, *args, **kwargs)
        return future.result(timeout=timeout_sec)


def load_env(path: Path) -> Dict[str, str]:
    values: Dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def json_dump(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def api_base(args: argparse.Namespace) -> str:
    return f"http://localhost:{args.ever_api_port}"


def safe_slug(value: str, default: str) -> str:
    chars = []
    for ch in value:
        if ch.isalnum():
            chars.append(ch.lower())
        elif ch in {"-", "_"}:
            chars.append(ch)
        else:
            chars.append("_")
    slug = "".join(chars).strip("_")
    return slug[:48] or default


def output_model_slug(model_name: str) -> str:
    return safe_slug(model_name, "model")


def compact_text(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip().splitlines()).strip()


def select_evenly(items: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    if limit <= 0 or len(items) <= limit:
        return list(items)
    if limit == 1:
        return [items[0]]
    last_index = len(items) - 1
    selected_indices = []
    for i in range(limit):
        index = round(i * last_index / (limit - 1))
        if not selected_indices or index != selected_indices[-1]:
            selected_indices.append(index)
    while len(selected_indices) < limit:
        candidate = selected_indices[-1] + 1
        if candidate > last_index:
            break
        selected_indices.append(candidate)
    return [items[index] for index in selected_indices[:limit]]


def parse_iso_from_ts_ms(ts_ms: Optional[float], fallback: datetime) -> str:
    if ts_ms:
        return datetime.fromtimestamp(float(ts_ms) / 1000, tz=timezone.utc).isoformat()
    return fallback.isoformat()


def normalize_message(raw: Dict[str, Any], idx: int) -> Optional[Dict[str, Any]]:
    text = compact_text(str(raw.get("text") or ""))
    if not text:
        return None
    role = "user" if raw.get("from_user") is True else "assistant"
    return {
        "idx": idx,
        "role": role,
        "content": text,
        "ts_ms": raw.get("ts_ms"),
        "is_easy": bool(raw.get("is_easy", False)),
        "is_del": bool(raw.get("is_del", False)),
        "is_fold": bool(raw.get("is_fold", False)),
        "order_id": raw.get("order_id") or "",
    }


def merge_consecutive_messages(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    for message in messages:
        if not merged or merged[-1]["role"] != message["role"]:
            merged.append(dict(message))
            continue
        merged[-1]["content"] = f'{merged[-1]["content"]}\n\n{message["content"]}'.strip()
        merged[-1]["end_idx"] = message["idx"]
        merged[-1]["end_ts_ms"] = message.get("ts_ms")
    for item in merged:
        item.setdefault("end_idx", item["idx"])
        item.setdefault("end_ts_ms", item.get("ts_ms"))
    return merged


def build_pair_slices(turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    pairs: List[Dict[str, Any]] = []
    pending_user: Optional[Dict[str, Any]] = None
    for turn in turns:
        if turn["role"] == "user":
            pending_user = turn
            continue
        if pending_user is None:
            continue
        pairs.append({"user": pending_user, "assistant": turn})
        pending_user = None
    return pairs


def first_summary_snapshot(row: Dict[str, Any]) -> Dict[str, Any]:
    summaries = row.get("summaries") or []
    if not summaries:
        return {}
    first = summaries[0] or {}
    summary = first.get("summary") or {}
    level_summary = summary.get("level_summary") or {}
    user_profile = summary.get("user_profile") or {}
    user_summary = summary.get("user_summary") or {}
    return {
        "user_profile": {
            "name": user_profile.get("name"),
            "gender": user_profile.get("gender"),
            "dob": user_profile.get("dob"),
            "problem": user_profile.get("problem"),
        },
        "user_summary": {
            "background_description": user_summary.get("background_description"),
            "user_latest_concern": user_summary.get("user_latest_concern"),
            "user_thoughts_and_concerns": user_summary.get("user_thoughts_and_concerns"),
        },
        "level_summary": {
            "user_brief_summary": level_summary.get("user_brief_summary"),
            "overall_brief_summary": level_summary.get("overall_brief_summary"),
        },
    }


def prepare_samples(args: argparse.Namespace) -> Dict[str, Any]:
    rows = []
    with args.input_jsonl.open(encoding="utf-8") as handle:
        for row_index, line in enumerate(handle, start=1):
            if args.max_users > 0 and len(rows) >= args.max_users:
                break
            payload = json.loads(line)
            info = payload.get("info") or {}
            raw_messages = payload.get("conversation") or []
            normalized = []
            for idx, raw in enumerate(raw_messages, start=1):
                message = normalize_message(raw, idx)
                if message is None:
                    continue
                if not args.include_deleted and message["is_del"]:
                    continue
                if not args.include_folded and message["is_fold"]:
                    continue
                if args.easy_only and not message["is_easy"]:
                    continue
                normalized.append(message)

            turns = merge_consecutive_messages(normalized)
            user_turns = [turn for turn in turns if turn["role"] == "user"]
            pair_slices = build_pair_slices(turns)

            selected_user_turns = select_evenly(user_turns, args.max_user_turns_per_user)
            selected_pair_slices = select_evenly(pair_slices, args.max_pairs_per_user)

            unique_id = str(info.get("unique_id") or info.get("pair_id") or f"row_{row_index:03d}")
            sample = {
                "row_index": row_index,
                "dataset_user_id": str(info.get("user_id") or ""),
                "dataset_pair_id": str(info.get("pair_id") or ""),
                "dataset_unique_id": unique_id,
                "advisor_name": info.get("advisor_name"),
                "style_code": info.get("style_code"),
                "message_stats": {
                    "raw_message_count": len(raw_messages),
                    "normalized_message_count": len(normalized),
                    "merged_turn_count": len(turns),
                    "user_turn_count": len(user_turns),
                    "pair_slice_count": len(pair_slices),
                    "selected_user_turn_count": len(selected_user_turns),
                    "selected_pair_slice_count": len(selected_pair_slices),
                },
                "summary_snapshot": first_summary_snapshot(payload),
                "selected_user_turns": selected_user_turns,
                "selected_pair_slices": selected_pair_slices,
            }
            rows.append(sample)

    return {
        "source_file": str(args.input_jsonl),
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "filters": {
            "include_deleted": args.include_deleted,
            "include_folded": args.include_folded,
            "easy_only": args.easy_only,
            "max_users": args.max_users,
            "max_user_turns_per_user": args.max_user_turns_per_user,
            "max_pairs_per_user": args.max_pairs_per_user,
            "selection_strategy": "evenly_spread",
        },
        "samples": rows,
    }


def mem0_config(env_map: Dict[str, str], args: argparse.Namespace, model_name: str) -> Dict[str, Any]:
    llm_key = os.environ.get("OPENAI_API_KEY") or env_map.get("LLM_API_KEY", "")
    llm_base = os.environ.get("OPENAI_BASE_URL") or env_map.get("LLM_BASE_URL", "http://192.168.12.226:7000/")
    emb_key = os.environ.get("SILICONFLOW_API_KEY") or env_map.get("VECTORIZE_API_KEY", "")
    emb_base = env_map.get("VECTORIZE_BASE_URL", "https://api.siliconflow.cn/v1")
    if not llm_key or not emb_key:
        raise RuntimeError("缺少 API Key，无法初始化 Mem0")
    os.environ["OPENAI_API_KEY"] = llm_key
    os.environ["OPENAI_BASE_URL"] = llm_base
    return {
        "version": "v1.1",
        "vector_store": {
            "provider": "pgvector",
            "config": {
                "host": args.mem0_pg_host,
                "port": args.mem0_pg_port,
                "dbname": args.mem0_pg_dbname,
                "user": args.mem0_pg_user,
                "password": args.mem0_pg_password,
                "collection_name": args.mem0_collection_name,
            },
        },
        "llm": {
            "provider": "openai",
            "config": {
                "model": model_name,
                "api_key": llm_key,
                "openai_base_url": llm_base,
            },
        },
        "embedder": {
            "provider": "openai",
            "config": {
                "model": args.mem0_embedding_model,
                "api_key": emb_key,
                "openai_base_url": emb_base,
            },
        },
        "reranker": {
            "provider": "llm_reranker",
            "config": {
                "provider": "openai",
                "model": args.mem0_reranker_model,
                "api_key": llm_key,
                "top_k": args.mem0_reranker_top_k,
                "temperature": 0.0,
                "max_tokens": args.mem0_reranker_max_tokens,
            },
        },
    }


def mem0_raw(args: argparse.Namespace, user_id: str) -> List[Dict[str, Any]]:
    connection = psycopg2.connect(
        host=args.mem0_pg_host,
        port=args.mem0_pg_port,
        dbname=args.mem0_pg_dbname,
        user=args.mem0_pg_user,
        password=args.mem0_pg_password,
    )
    try:
        with connection.cursor() as cursor:
            query = sql.SQL(
                """
                SELECT id,
                       payload->>'user_id',
                       payload->>'data',
                       payload->'metadata',
                       payload->>'hash',
                       payload->>'created_at',
                       payload->>'updated_at'
                FROM {table_name}
                WHERE payload->>'user_id' = %s
                ORDER BY payload->>'created_at' DESC
                LIMIT 1000
                """
            ).format(table_name=sql.Identifier(args.mem0_collection_name))
            cursor.execute(
                query,
                (user_id,),
            )
            rows = cursor.fetchall()
    finally:
        connection.close()

    return [
        {
            "id": str(row[0]),
            "user_id": row[1],
            "memory": row[2],
            "metadata": row[3],
            "hash": row[4],
            "created_at": row[5],
            "updated_at": row[6],
        }
        for row in rows
    ]


def build_mem0_messages(mode: str, sample: Dict[str, Any]) -> List[List[Dict[str, str]]]:
    if mode == "user_only":
        return [[{"role": "user", "content": item["content"]}] for item in sample["selected_user_turns"]]

    payloads = []
    for pair in sample["selected_pair_slices"]:
        payloads.append(
            [
                {"role": "user", "content": pair["user"]["content"]},
                {"role": "assistant", "content": pair["assistant"]["content"]},
            ]
        )
    return payloads


def run_mem0_mode(
    prepared: Dict[str, Any],
    mode: str,
    args: argparse.Namespace,
    output_dir: Path,
    model_name: str,
    env_map: Dict[str, str],
) -> Dict[str, Any]:
    started_at = datetime.now(timezone.utc).isoformat()
    adapter = Mem0Adapter(
        args=args,
        env_map=env_map,
        model_name=model_name,
        ingest_mode=mode,
        source_file=prepared["source_file"],
    )
    user_results = []
    total_input_count = 0
    total_added_count = 0
    total_error_count = 0

    for sample in prepared["samples"]:
        case_result = adapter.write_conversation(sample)
        total_input_count += case_result["input_count"]
        total_added_count += case_result["added_count"]
        total_error_count += case_result["error_count"]
        user_results.append(case_result)
    raw_path = adapter.export_raw_storage(output_dir)
    return {
        "framework": "mem0",
        "mode": mode,
        "model_variant": model_name,
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": len(prepared["samples"]),
        "total_input_count": total_input_count,
        "total_added_count": total_added_count,
        "total_error_count": total_error_count,
        "user_results": user_results,
        "raw_storage_file": str(raw_path),
    }


def health_ok(args: argparse.Namespace) -> bool:
    try:
        response = requests.get(f"{api_base(args)}/health", timeout=5)
        return response.status_code == 200 and response.json().get("status") == "healthy"
    except Exception:
        return False


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def stop_port_listener(port: int) -> None:
    try:
        output = subprocess.check_output(
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except subprocess.CalledProcessError:
        return
    pids = [int(item.strip()) for item in output.splitlines() if item.strip().isdigit()]
    for pid in pids:
        if pid == os.getpid():
            continue
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.time() + 8
    while time.time() < deadline:
        if not any(pid_alive(pid) for pid in pids):
            return
        time.sleep(0.2)
    for pid in pids:
        if pid_alive(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def start_evermemos_if_needed(
    args: argparse.Namespace,
    server_log_path: Path,
    model_name: str,
) -> Optional[subprocess.Popen]:
    if args.ever_force_restart:
        stop_port_listener(args.ever_api_port)
        time.sleep(1)
    if health_ok(args):
        return None
    env = os.environ.copy()
    env.update(
        {
            "MEMSYS_PORT": str(args.ever_api_port),
            "API_BASE_URL": f"http://localhost:{args.ever_api_port}",
            "BOUNDARY_LLM_RETRIES": "1",
            "BOUNDARY_FALLBACK_ENABLED": "true",
            "BOUNDARY_FALLBACK_HISTORY_MESSAGE_LIMIT": str(args.ever_fallback_history_limit),
            "BOUNDARY_FALLBACK_TIME_GAP_SECONDS": str(args.ever_fallback_time_gap_sec),
            "BOUNDARY_HARD_MESSAGE_LIMIT": str(args.ever_boundary_hard_message_limit),
            "BOUNDARY_HARD_TOKEN_LIMIT": str(args.ever_boundary_hard_token_limit),
            "LLM_REQUEST_MAX_RETRIES": str(args.ever_llm_request_retries),
            "LLM_REQUEST_TIMEOUT_SEC": str(args.ever_llm_timeout_sec),
            "EPISODE_LLM_RETRIES": str(args.ever_episode_llm_retries),
            "EPISODE_FALLBACK_ENABLED": "true",
            "MEMORIZE_DISABLE_AUX_MEMORY": "true",
            "MILVUS_PORT": str(args.ever_milvus_port),
            "LLM_MODEL": model_name,
        }
    )
    handle = server_log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        ["uv", "run", "python", "src/run.py"],
        cwd=str(EVERMEMOS_DIR),
        stdout=handle,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    process._log_handle = handle  # type: ignore[attr-defined]
    start_at = time.time()
    while time.time() - start_at < args.ever_start_timeout_sec:
        if health_ok(args):
            return process
        if process.poll() is not None:
            break
        time.sleep(2)
    raise RuntimeError("EverMemOS 启动失败")


def stop_evermemos(process: Optional[subprocess.Popen]) -> None:
    if process is None:
        return
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=10)
    handle = getattr(process, "_log_handle", None)
    if handle:
        handle.close()


def flatten(raw: Any) -> List[Dict[str, Any]]:
    if not raw:
        return []
    if isinstance(raw, list):
        flattened: List[Dict[str, Any]] = []
        for item in raw:
            if isinstance(item, dict):
                if len(item) == 1 and isinstance(next(iter(item.values())), list):
                    flattened.extend(next(iter(item.values())))
                else:
                    flattened.append(item)
            elif isinstance(item, list):
                flattened.extend(item)
        return flattened
    if isinstance(raw, dict):
        if len(raw) == 1 and isinstance(next(iter(raw.values())), list):
            return next(iter(raw.values()))
        return [raw]
    return []


def init_meta(args: argparse.Namespace, group_id: str, group_name: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "version": "1.0.0",
        "scene": "assistant",
        "scene_desc": {},
        "name": group_name,
        "description": "chat jsonl framework test",
        "group_id": group_id,
        "created_at": now,
        "default_timezone": "Asia/Shanghai",
        "user_details": {
            "User": {"full_name": "DatasetUser", "role": "user", "extra": {}},
            "Assistant": {"full_name": "DatasetAssistant", "role": "assistant", "extra": {}},
        },
    }
    response = requests.post(f"{api_base(args)}/api/v1/memories/conversation-meta", json=payload, timeout=20)
    response.raise_for_status()


def post_msg(args: argparse.Namespace, group_id: str, group_name: str, idx: int, role: str, content: str, create_time: str) -> int:
    sender = "User" if role == "user" else "Assistant"
    payload = {
        "message_id": f"chat_jsonl_{group_id}_{idx}",
        "create_time": create_time,
        "sender": sender,
        "sender_name": sender,
        "type": "text",
        "content": content,
        "group_id": group_id,
        "group_name": group_name,
        "scene": "assistant",
        "role": role,
    }
    response = requests.post(
        f"{api_base(args)}/api/v1/memories",
        params={"sync_mode": "false"},
        json=payload,
        timeout=90,
    )
    response.raise_for_status()
    return int(response.json().get("result", {}).get("count", 0))


def fetch_episodic(args: argparse.Namespace, group_id: str) -> Dict[str, Any]:
    response = requests.get(
        f"{api_base(args)}/api/v1/memories",
        params={"group_id": group_id, "memory_type": "episodic_memory", "limit": 500},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def wait_episodic(args: argparse.Namespace, group_id: str, timeout_sec: int) -> List[Dict[str, Any]]:
    start_at = time.time()
    latest: List[Dict[str, Any]] = []
    while time.time() - start_at < timeout_sec:
        try:
            latest = flatten(fetch_episodic(args, group_id).get("result", {}).get("memories", []))
            if latest:
                return latest
        except Exception:
            pass
        time.sleep(5)
    return latest


def build_ever_stream(mode: str, sample: Dict[str, Any]) -> List[Dict[str, Any]]:
    if mode == "user_only":
        return [{"role": "user", "content": item["content"], "ts_ms": item.get("ts_ms")} for item in sample["selected_user_turns"]]
    stream = []
    for pair in sample["selected_pair_slices"]:
        stream.append({"role": "user", "content": pair["user"]["content"], "ts_ms": pair["user"].get("ts_ms")})
        stream.append({"role": "assistant", "content": pair["assistant"]["content"], "ts_ms": pair["assistant"].get("ts_ms")})
    return stream


def run_evermemos_mode(
    prepared: Dict[str, Any],
    mode: str,
    args: argparse.Namespace,
    output_dir: Path,
    model_name: str,
) -> Dict[str, Any]:
    started_at = datetime.now(timezone.utc).isoformat()
    adapter = EverMemOSAdapter(
        args=args,
        model_name=model_name,
        ingest_mode=mode,
        source_file=prepared["source_file"],
        root_dir=ROOT,
        requests_module=requests,
    )
    user_results = []
    total_input_count = 0
    total_trigger_count = 0
    total_error_count = 0

    for sample in prepared["samples"]:
        case_result = adapter.write_conversation(sample)
        total_input_count += case_result["input_message_count"]
        total_trigger_count += case_result["extracted_trigger_count"]
        total_error_count += case_result["post_error_count"]
        user_results.append(case_result)
    raw_path = adapter.export_raw_storage(output_dir)
    return {
        "framework": "evermemos",
        "mode": mode,
        "model_variant": model_name,
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": len(prepared["samples"]),
        "total_input_count": total_input_count,
        "total_trigger_count": total_trigger_count,
        "total_error_count": total_error_count,
        "user_results": user_results,
        "raw_storage_file": str(raw_path),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="直接读取 chat JSONL，执行 mem0 / EverMemOS 四种模式测试并导出原始存储。",
    )
    parser.add_argument("input_jsonl", type=Path, help="输入数据文件，例如 chat_len_gt_1000_10_users.jsonl")
    parser.add_argument("--frameworks", nargs="+", choices=["mem0", "evermemos"], default=["mem0", "evermemos"])
    parser.add_argument("--modes", nargs="+", choices=["user_only", "pair_slice"], default=["user_only", "pair_slice"])
    parser.add_argument("--max-users", type=int, default=10, help="最多处理多少条 JSONL 记录；0 表示不限制")
    parser.add_argument("--max-user-turns-per-user", type=int, default=120, help="每个用户在 user_only 模式最多取多少个用户 turn")
    parser.add_argument("--max-pairs-per-user", type=int, default=120, help="每个用户在 pair_slice 模式最多取多少个 user+assistant 切片")
    parser.add_argument("--include-deleted", action="store_true", help="默认跳过 is_del=true 的消息；加上该参数则保留")
    parser.add_argument("--include-folded", action="store_true", help="默认跳过 is_fold=true 的消息；加上该参数则保留")
    parser.add_argument("--easy-only", action="store_true", help="仅保留 is_easy=true 的消息")
    parser.add_argument("--output-dir", type=Path, default=None, help="输出目录；默认自动生成时间戳目录")
    parser.add_argument("--prepare-only", action="store_true", help="只解析并导出 prepared_dataset.json，不执行框架测试")
    parser.add_argument(
        "--llm-model-variants",
        nargs="+",
        default=None,
        help="实验变量组；会同时作用于 Mem0 主 LLM 和 EverMemOS 的 LLM_MODEL，例如: gpt-4o-mini gpt-5-mini",
    )

    parser.add_argument("--mem0-llm-model", default="gpt-4o-mini", help="Mem0 默认主 LLM；未指定 --llm-model-variants 时作为默认值")
    parser.add_argument("--mem0-embedding-model", default="Qwen/Qwen3-Embedding-8B")
    parser.add_argument("--mem0-reranker-model", default="gpt-4o-mini")
    parser.add_argument("--mem0-reranker-top-k", type=int, default=5)
    parser.add_argument("--mem0-reranker-max-tokens", type=int, default=60)
    parser.add_argument("--mem0-add-timeout-sec", type=int, default=45)
    parser.add_argument("--mem0-query-timeout-sec", type=int, default=30)
    parser.add_argument("--mem0-pg-host", default="localhost")
    parser.add_argument("--mem0-pg-port", type=int, default=8432)
    parser.add_argument("--mem0-pg-dbname", default="postgres")
    parser.add_argument("--mem0-pg-user", default="postgres")
    parser.add_argument("--mem0-pg-password", default="postgres")
    parser.add_argument("--mem0-collection-name", default="memories")

    parser.add_argument("--ever-api-port", type=int, default=1995, help="用于 healthcheck / API 请求 / 杀端口；若改端口，需要 EverMemOS 自身也监听同端口")
    parser.set_defaults(ever_force_restart=True)
    parser.add_argument("--ever-force-restart", dest="ever_force_restart", action="store_true")
    parser.add_argument("--ever-no-force-restart", dest="ever_force_restart", action="store_false")
    parser.add_argument("--ever-hard-message-limit", dest="ever_boundary_hard_message_limit", type=int, default=10)
    parser.add_argument("--ever-hard-token-limit", dest="ever_boundary_hard_token_limit", type=int, default=4096)
    parser.add_argument("--ever-fallback-history-limit", type=int, default=6)
    parser.add_argument("--ever-fallback-time-gap-sec", type=int, default=3600)
    parser.add_argument("--ever-llm-request-retries", type=int, default=3)
    parser.add_argument("--ever-llm-timeout-sec", type=int, default=45)
    parser.add_argument("--ever-episode-llm-retries", type=int, default=3)
    parser.add_argument("--ever-start-timeout-sec", type=int, default=220)
    parser.add_argument("--ever-wait-episodic-timeout-sec", type=int, default=150)
    parser.add_argument("--ever-post-sleep-sec", type=float, default=0.3)
    parser.add_argument("--ever-milvus-port", type=int, default=29530)
    return parser.parse_args()


def resolve_llm_model_variants(args: argparse.Namespace, env_map: Dict[str, str]) -> List[str]:
    if args.llm_model_variants:
        return args.llm_model_variants
    base_model = env_map.get("LLM_MODEL") or args.mem0_llm_model
    return [base_model]


def main() -> int:
    args = parse_args()
    if not args.input_jsonl.exists():
        raise FileNotFoundError(f"输入文件不存在: {args.input_jsonl}")

    clear_proxy_env()
    output_dir = args.output_dir or (ROOT / "outputs" / f"chat_jsonl_tests_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    output_dir.mkdir(parents=True, exist_ok=True)

    prepared = prepare_samples(args)
    prepared_path = output_dir / "prepared_dataset.json"
    json_dump(prepared_path, prepared)

    results: Dict[str, Any] = {}
    if args.prepare_only:
        print(json.dumps({"prepared_dataset_file": str(prepared_path), "report_file": None}, ensure_ascii=False, indent=2))
        return 0

    env_map = load_env(EVERMEMOS_DIR / ".env")
    llm_model_variants = resolve_llm_model_variants(args, env_map)

    if "mem0" in args.frameworks:
        for model_name in llm_model_variants:
            for mode in args.modes:
                key = f"mem0__{output_model_slug(model_name)}__{mode}"
                results[key] = run_mem0_mode(prepared, mode, args, output_dir, model_name, env_map)

    if "evermemos" in args.frameworks:
        for model_name in llm_model_variants:
            adapter = EverMemOSAdapter(
                args=args,
                model_name=model_name,
                ingest_mode=args.modes[0],
                source_file=prepared["source_file"],
                root_dir=ROOT,
                requests_module=requests,
            )
            ever_process: Optional[subprocess.Popen] = adapter.start_if_needed(
                output_dir / f"evermemos_server_{output_model_slug(model_name)}.log"
            )
            try:
                for mode in args.modes:
                    key = f"evermemos__{output_model_slug(model_name)}__{mode}"
                    results[key] = run_evermemos_mode(prepared, mode, args, output_dir, model_name)
            finally:
                adapter.stop(ever_process)

    report_path = output_dir / "framework_test_report.json"
    json_dump(
        report_path,
        {
            "source_file": str(args.input_jsonl),
            "prepared_dataset_file": str(prepared_path),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "frameworks": args.frameworks,
            "modes": args.modes,
            "llm_model_variants": llm_model_variants,
            "mem0_reranker_model": args.mem0_reranker_model,
            "evermemos_embedding_model": env_map.get("VECTORIZE_MODEL"),
            "evermemos_rerank_model": env_map.get("RERANK_MODEL"),
            "results": results,
        },
    )
    print(json.dumps({"prepared_dataset_file": str(prepared_path), "report_file": str(report_path)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
