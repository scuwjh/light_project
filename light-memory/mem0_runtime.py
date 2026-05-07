import asyncio
import fcntl
import hashlib
import json
import logging
import math
import os
import time
import tomllib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import mem0
from mem0 import AsyncMemory
from mem0.memory.request_timing import record_request_timing
from mem0.memory.utils import remove_code_blocks
from qdrant_client import QdrantClient

import httpx

from alerting import alert_manager
from config import (
    PROJECT_ROOT,
    conf,
    get_alerting_conf,
    get_debug_replay_conf,
    get_highlight_api_conf,
    get_timeline_conf,
    get_timeline_product_conf,
    resolve_conf_path,
)
from debug_replay_store import AnchorVersionRecord, DebugReplayStore, FactVersionRecord
from log_support import build_default_log_id
from schema import (
    MemoryItem,
    MemoryRequest,
    MemoryRetrieveRequest,
    MemoryRetrieveResponse,
    MemoryWriteResponse,
    TimelineCreateRequest,
    TimelineDeleteRequest,
    TimelineItem,
    TimelineListRequest,
    TimelineListResponse,
    TimelineMutationResponse,
    TimelineUpdateRequest,
)
from fact_seq_store import FactSeqInfo, FactSeqStore
from timeline_store import TimelineStore


logger = logging.getLogger(__name__)


class Mem0Runtime:
    """封装 light_memory 的主运行时, 负责 mem0 调用, timeline 驱动和接口侧数据组装。"""

    def __init__(self):
        self.memory: AsyncMemory | None = None
        self.fact_prompt = ""
        self.update_prompt = ""
        self.memory_anchor_prompt: str | None = None
        self.timeline_prompt = ""
        self.timeline_store: TimelineStore | None = None
        self.fact_seq_store: FactSeqStore | None = None
        self.debug_replay_store: DebugReplayStore | None = None
        self.history_lock_fp = None
        self.last_request_fact_prompt: str | None = None
        self.last_request_update_prompt: str | None = None
        self.fact_extract_seq_lock = asyncio.Lock()

    async def startup(self) -> None:
        self._validate_mem0_import_source()
        self._prepare_dirs()
        self._sanitize_process_env()
        self.fact_prompt = self._read_prompt(conf.prompts.fact_prompt_file)
        self.update_prompt = self._read_prompt(conf.prompts.update_prompt_file)
        self.memory_anchor_prompt = self._read_memory_anchor_prompt()
        self._init_timeline_components()
        self._init_fact_seq_store()
        self._init_debug_replay_store()
        self._acquire_history_lock()
        try:
            await asyncio.to_thread(self._validate_qdrant_collection)
            self.memory = await AsyncMemory.from_config(self._build_mem0_config())
            self._apply_llm_request_timeout()
            self._apply_llm_error_alert_callback()
        except Exception:
            self._release_history_lock()
            raise

    async def shutdown(self) -> None:
        if self.memory is not None:
            await self._close_memory()
            self.memory = None
        if self.timeline_store is not None:
            await self.timeline_store.close()
            self.timeline_store = None
        if self.fact_seq_store is not None:
            await self.fact_seq_store.close()
            self.fact_seq_store = None
        if self.debug_replay_store is not None:
            await asyncio.to_thread(self.debug_replay_store.close)
            self.debug_replay_store = None
        self._release_history_lock()


    async def write(self, req: MemoryRequest) -> MemoryWriteResponse:
        """写入 fact 记忆, 并在主写入成功后同步尝试触发 timeline 生成。"""
        if not req.msgs:
            raise ValueError("msgs 不能为空。")
        if self.memory is None:
            raise RuntimeError("mem0 runtime 尚未初始化。")

        started_at = time.perf_counter()
        log_id = self._get_log_id(req.log_id)
        fact_prompt = self._resolve_request_prompt(req.fact_prompt, self.fact_prompt)
        update_prompt = self._resolve_request_prompt(req.update_prompt, self.update_prompt)
        self._warn_if_prompt_changed(log_id=log_id, fact_prompt=fact_prompt, update_prompt=update_prompt)
        self._set_mem0_prompts(
            fact_prompt=fact_prompt,
            update_prompt=update_prompt,
        )
        self.last_request_fact_prompt = fact_prompt
        self.last_request_update_prompt = update_prompt
        seq_info = await self._next_fact_extract_seq(req)
        anchor_before = await self._get_anchor_state_for_debug(
            user_id=req.user_id,
            assistant_id=req.assistant_id,
            group_id=req.group_id,
        )
        response = await self.memory.add(
            messages=self._build_messages(req.msgs, req.user_name, req.bot_name),
            user_id=req.user_id,
            agent_id=req.assistant_id,
            run_id=req.group_id,
            metadata=self._build_metadata(req, log_id, seq_info.seq, seq_info.msg_cursor),
        )
        try:
            await self._record_debug_replay_after_write(
                req=req,
                log_id=log_id,
                seq_info=seq_info,
                fact_results=response.get("results", []),
                anchor_before=anchor_before,
            )
        except Exception as exc:
            self._alert_runtime_exception(
                title="Debug 回放版本记录异常报警",
                exc=exc,
                dedupe_key=f"runtime:debug_replay_record:{type(exc).__name__}",
                scope_key=build_default_log_id(req),
                context={
                    "user_id": req.user_id,
                    "assistant_id": req.assistant_id,
                    "group_id": req.group_id,
                    "product": req.product,
                    "stage": "debug_replay_record",
                },
            )
            logger.exception(
                "debug replay record failed user_id=%s assistant_id=%s group_id=%s product=%s",
                req.user_id,
                req.assistant_id,
                req.group_id,
                req.product,
            )
        try:
            await self._maybe_generate_timeline(req=req)
        except Exception as exc:
            self._alert_runtime_exception(
                title="Timeline 同步生成异常报警",
                exc=exc,
                dedupe_key=f"runtime:timeline_generate_after_write:{type(exc).__name__}",
                scope_key=build_default_log_id(req),
                context={
                    "user_id": req.user_id,
                    "assistant_id": req.assistant_id,
                    "group_id": req.group_id,
                    "product": req.product,
                    "stage": "timeline_generate_after_write",
                },
            )
            logger.exception(
                "timeline generation failed after fact write user_id=%s assistant_id=%s group_id=%s product=%s",
                req.user_id,
                req.assistant_id,
                req.group_id,
                req.product,
            )
        results = response.get("results", [])
        await self._enrich_keywords(results, req)
        new_memories = [self._to_memory_item(item, req.user_name, req.bot_name) for item in results]
        return MemoryWriteResponse(
            log_id=log_id,
            status="ok",
            new_memories=new_memories,
            duration_ms=round((time.perf_counter() - started_at) * 1000, 2),
        )

    async def retrieve(self, req: MemoryRetrieveRequest) -> MemoryRetrieveResponse:
        """按 fact / timeline / all 三种模式检索, 并返回统一的 memory item 结构。"""
        if self.memory is None:
            raise RuntimeError("mem0 runtime 尚未初始化。")

        query = (req.query or "").strip() or self._build_query_from_msgs(req.msgs)
        if not query:
            raise ValueError("query 不能为空，且 msgs 里也没有可用于检索的内容。")

        started_at = time.perf_counter()
        user_id = req.user_id
        agent_id = req.assistant_id if req.retrieve_range == "session" else None
        run_id = req.group_id if req.retrieve_range == "session" else None
        top_k = req.top_k or conf.mem0.top_k_default
        retrieve_type = (req.retrieve_type or "all").strip().lower()

        max_seq = req.max_fact_extract_seq
        max_msg_cursor = req.max_extract_msg_cursor

        if retrieve_type == "fact":
            raw_memories = await self._retrieve_fact_memories(
                query=query,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                top_k=top_k,
                max_fact_extract_seq=max_seq,
                max_extract_msg_cursor=max_msg_cursor,
            )
        elif retrieve_type == "timeline":
            raw_memories = await self._retrieve_timeline_memories(
                query=query,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                top_k=top_k,
            )
        elif retrieve_type == "all":
            fact_memories = await self._retrieve_fact_memories(
                query=query,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                top_k=top_k,
                max_fact_extract_seq=max_seq,
                max_extract_msg_cursor=max_msg_cursor,
            )
            timeline_memories = await self._retrieve_timeline_memories(
                query=query,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                top_k=top_k,
            )
            raw_memories = self._merge_retrieve_results(fact_memories, timeline_memories, top_k)
        else:
            raise ValueError(f"retrieve_type 不支持: {req.retrieve_type}")

        memories = [self._to_memory_item(item, req.user_name, req.bot_name) for item in raw_memories]
        summary = await self._get_summary_for_retrieve(req)
        return MemoryRetrieveResponse(
            log_id=self._get_log_id(req.log_id),
            memories=memories,
            formatted_prompt=self._build_formatted_prompt_with_summary(memories, summary, retrieve_type),
            summary=summary,
            duration_ms=round((time.perf_counter() - started_at) * 1000, 2),
        )

    async def raw_list(self, req: MemoryRetrieveRequest) -> MemoryRetrieveResponse:
        """按过滤条件直接列出向量库中的原始记忆, 不做语义检索。"""
        if self.memory is None:
            raise RuntimeError("mem0 runtime 尚未初始化。")

        started_at = time.perf_counter()
        user_id = req.user_id
        agent_id = req.assistant_id if req.retrieve_range == "session" else None
        run_id = req.group_id if req.retrieve_range == "session" else None
        top_k = req.top_k or conf.mem0.top_k_default
        retrieve_type = (req.retrieve_type or "all").strip().lower()
        max_seq = req.max_fact_extract_seq
        max_msg_cursor = req.max_extract_msg_cursor

        if retrieve_type == "fact":
            if self._should_use_debug_replay_cursor(max_msg_cursor):
                raw_memories = await self._raw_list_fact_memories_from_debug_replay(
                    user_id=user_id,
                    agent_id=agent_id,
                    run_id=run_id,
                    top_k=top_k,
                    max_fact_extract_seq=max_seq,
                    max_extract_msg_cursor=max_msg_cursor,
                )
            else:
                raw_memories = await self._raw_list_fact_memories(
                    user_id=user_id,
                    agent_id=agent_id,
                    run_id=run_id,
                    top_k=top_k,
                    max_fact_extract_seq=max_seq,
                    max_extract_msg_cursor=max_msg_cursor,
                )
        elif retrieve_type == "timeline":
            raw_memories = await self._raw_list_timeline_memories(
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                top_k=top_k,
            )
        elif retrieve_type == "all":
            if self._should_use_debug_replay_cursor(max_msg_cursor):
                fact_memories = await self._raw_list_fact_memories_from_debug_replay(
                    user_id=user_id,
                    agent_id=agent_id,
                    run_id=run_id,
                    top_k=top_k,
                    max_fact_extract_seq=max_seq,
                    max_extract_msg_cursor=max_msg_cursor,
                )
            else:
                fact_memories = await self._raw_list_fact_memories(
                    user_id=user_id,
                    agent_id=agent_id,
                    run_id=run_id,
                    top_k=top_k,
                    max_fact_extract_seq=max_seq,
                    max_extract_msg_cursor=max_msg_cursor,
                )
            timeline_memories = await self._raw_list_timeline_memories(
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                top_k=top_k,
            )
            raw_memories = self._merge_retrieve_results(fact_memories, timeline_memories, top_k)
        else:
            raise ValueError(f"retrieve_type 不支持: {req.retrieve_type}")

        memories = [self._to_memory_item(item, req.user_name, req.bot_name) for item in raw_memories]
        return MemoryRetrieveResponse(
            log_id=self._get_log_id(req.log_id),
            memories=memories,
            formatted_prompt=self.build_formatted_prompt_for_retrieve_type(memories, retrieve_type),
            duration_ms=round((time.perf_counter() - started_at) * 1000, 2),
        )

    def _build_formatted_prompt_with_summary(
        self, memories: list[MemoryItem], summary: str | None, retrieve_type: str
    ) -> str:
        """按 render_user_designed 逻辑，把 summary + memories 合并成带优先级说明的 prompt block。"""
        if retrieve_type == "fact":
            filtered = [m for m in memories if m.memory_layer == "fact"]
        elif retrieve_type == "timeline":
            filtered = [m for m in memories if m.memory_layer == "timeline"]
        else:
            filtered = memories

        clean_summary = (summary or "").replace("\n", " ").strip()
        fact_text = "\n".join(f"- {m.content.strip()}" for m in filtered)

        if not clean_summary and not fact_text:
            return ""

        return (
            "## Summary & Fact Memory\n\n"
            "The following content consists of factual memories extracted from your past conversation history with the user.\n\n"
            "The prompt instructions above establish your general baseline persona. However, during past interactions, "
            "the user may have established more specific, concrete details, preferences, or boundaries that might differ "
            "from or even contradict your default persona settings.\n\n"
            "Therefore, you **MUST pay attention** to the content below and use it as the highest priority context to generate your response.\n\n"
            "- **Summary**: A third-person description providing the overarching background context.\n"
            "- **Facts**: Specific factual statements established during past interactions.\n\n"
            f"[Summary]\n{clean_summary}\n\n"
            f"[Facts]\n{fact_text}"
        )

    def build_formatted_prompt(self, memories: list[MemoryItem]) -> str:
        """把检索结果格式化成可直接拼进上游 prompt 的文本。"""
        if not memories:
            return ""
        lines = []
        for memory in memories:
            lines.append(f"- {memory.content}")
        return "\n".join(lines)

    def build_formatted_prompt_for_retrieve_type(self, memories: list[MemoryItem], retrieve_type: str) -> str:
        """按检索类型裁剪 prompt 内容, 避免 fact / timeline 混用时格式失控。"""
        if retrieve_type == "fact":
            return self.build_formatted_prompt([memory for memory in memories if memory.memory_layer == "fact"])
        if retrieve_type == "timeline":
            return self.build_formatted_prompt([memory for memory in memories if memory.memory_layer == "timeline"])
        return self.build_formatted_prompt(memories)

    async def _retrieve_fact_memories(
        self,
        *,
        query: str,
        user_id: str,
        agent_id: str | None,
        run_id: str | None,
        top_k: int,
        max_fact_extract_seq: int | None = None,
        max_extract_msg_cursor: int | None = None,
    ) -> list[dict[str, Any]]:
        """只查 fact layer, 保证 agent 侧普通检索和 timeline 检索彼此隔离。"""
        if self.memory is None:
            return []
        if self._should_use_debug_replay_cursor(max_extract_msg_cursor):
            return await self._retrieve_fact_memories_from_debug_replay(
                query=query,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                top_k=top_k,
                max_fact_extract_seq=max_fact_extract_seq,
                max_extract_msg_cursor=max_extract_msg_cursor,
            )

        filters: dict[str, Any] = {"memory_layer": "fact"}
        if max_fact_extract_seq is not None:
            filters["fact_extract_seq"] = {"lte": max_fact_extract_seq}
        if max_extract_msg_cursor is not None:
            filters["extract_msg_cursor"] = {"lte": max_extract_msg_cursor}
        response = await self.memory.search(
            query=query,
            user_id=user_id,
            agent_id=agent_id,
            run_id=run_id,
            limit=top_k,
            rerank=False,
            filters=filters,
        )
        return response.get("results", [])

    async def _raw_list_fact_memories(
        self,
        *,
        user_id: str,
        agent_id: str | None,
        run_id: str | None,
        top_k: int,
        max_fact_extract_seq: int | None = None,
        max_extract_msg_cursor: int | None = None,
    ) -> list[dict[str, Any]]:
        if self.memory is None:
            return []
        filters: dict[str, Any] = {"memory_layer": "fact"}
        if max_fact_extract_seq is not None:
            filters["fact_extract_seq"] = {"lte": max_fact_extract_seq}
        if max_extract_msg_cursor is not None:
            filters["extract_msg_cursor"] = {"lte": max_extract_msg_cursor}
        response = await self.memory.get_all(
            user_id=user_id,
            agent_id=agent_id,
            run_id=run_id,
            filters=filters,
            limit=top_k,
        )
        return response.get("results", [])

    async def _raw_list_timeline_memories(
        self,
        *,
        user_id: str,
        agent_id: str | None,
        run_id: str | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        if self.memory is None:
            return []
        response = await self.memory.get_all(
            user_id=user_id,
            agent_id=agent_id,
            run_id=run_id,
            filters={"memory_layer": "timeline"},
            limit=top_k,
        )
        return response.get("results", [])

    def _should_use_debug_replay_cursor(self, max_extract_msg_cursor: int | None) -> bool:
        debug_replay_conf = get_debug_replay_conf()
        if debug_replay_conf is None or not debug_replay_conf.enabled:
            return False
        if self.debug_replay_store is None:
            return False
        return max_extract_msg_cursor is not None

    async def _retrieve_fact_memories_from_debug_replay(
        self,
        *,
        query: str,
        user_id: str,
        agent_id: str | None,
        run_id: str | None,
        top_k: int,
        max_fact_extract_seq: int | None,
        max_extract_msg_cursor: int | None,
    ) -> list[dict[str, Any]]:
        if self.debug_replay_store is None or max_extract_msg_cursor is None:
            return []

        rows = await asyncio.to_thread(
            self.debug_replay_store.list_active_fact_versions,
            user_id=user_id,
            assistant_id=agent_id,
            group_id=run_id,
            max_extract_msg_cursor=max_extract_msg_cursor,
            max_fact_extract_seq=max_fact_extract_seq,
            limit=None,
        )
        if not rows:
            return []

        query_embedding: list[float] = []
        try:
            query_embedding = await self._embed_for_debug_replay(query)
        except Exception:
            logger.exception("debug replay query embedding failed; fallback to non-semantic ordering")
            query_embedding = []
        has_query_embedding = bool(query_embedding)

        search_started = time.perf_counter()
        scored_items: list[dict[str, Any]] = []
        for row in rows:
            score = 0.0 if not has_query_embedding else -1.0
            raw_embedding = row.get("embedding_json")
            if has_query_embedding and raw_embedding:
                try:
                    candidate_embedding = json.loads(raw_embedding)
                    score = self._cosine_similarity(query_embedding, candidate_embedding)
                except (TypeError, ValueError, json.JSONDecodeError):
                    score = -1.0
            scored_items.append(self._debug_fact_row_to_memory_item(row, score=score))
        record_request_timing("vector_search", (time.perf_counter() - search_started) * 1000)

        scored_items.sort(
            key=lambda item: (
                float(item.get("score") or 0.0),
                int((item.get("metadata") or {}).get("extract_msg_cursor", 0)),
                int((item.get("metadata") or {}).get("fact_extract_seq", 0)),
            ),
            reverse=True,
        )
        return scored_items[:top_k]

    async def _raw_list_fact_memories_from_debug_replay(
        self,
        *,
        user_id: str,
        agent_id: str | None,
        run_id: str | None,
        top_k: int,
        max_fact_extract_seq: int | None,
        max_extract_msg_cursor: int | None,
    ) -> list[dict[str, Any]]:
        if self.debug_replay_store is None or max_extract_msg_cursor is None:
            return []
        rows = await asyncio.to_thread(
            self.debug_replay_store.list_active_fact_versions,
            user_id=user_id,
            assistant_id=agent_id,
            group_id=run_id,
            max_extract_msg_cursor=max_extract_msg_cursor,
            max_fact_extract_seq=max_fact_extract_seq,
            limit=top_k,
        )
        return [self._debug_fact_row_to_memory_item(row, score=0.0) for row in rows]

    async def _record_debug_replay_after_write(
        self,
        *,
        req: MemoryRequest,
        log_id: str,
        seq_info: FactSeqInfo,
        fact_results: list[dict[str, Any]],
        anchor_before: dict[str, Any] | None,
    ) -> None:
        if self.debug_replay_store is None or self.memory is None:
            return

        created_at = self._now_iso()
        fact_records: list[FactVersionRecord] = []
        for item in fact_results:
            event = str(item.get("event") or "").strip().upper()
            if event not in {"ADD", "UPDATE", "DELETE"}:
                continue
            logical_memory_id = str(item.get("id") or "").strip()
            if not logical_memory_id:
                continue
            content: str | None = None
            content_raw = item.get("memory")
            if content_raw is not None:
                normalized_content = str(content_raw).strip()
                content = normalized_content if normalized_content else None
            embedding: list[float] | None = None
            if event in {"ADD", "UPDATE"} and content:
                embedding = await self._embed_for_debug_replay(content)

            fact_records.append(
                FactVersionRecord(
                    logical_memory_id=logical_memory_id,
                    event=event,
                    content=content,
                    embedding=embedding,
                    user_id=req.user_id,
                    assistant_id=req.assistant_id,
                    group_id=req.group_id,
                    product=req.product,
                    memory_layer="fact",
                    memory_type="default",
                    fact_extract_seq=seq_info.seq,
                    extract_msg_cursor=seq_info.msg_cursor,
                    source_log_id=log_id,
                    created_at=created_at,
                )
            )
        if fact_records:
            await asyncio.to_thread(self.debug_replay_store.add_fact_versions, fact_records)

        anchor_after = await self._get_anchor_state_for_debug(
            user_id=req.user_id,
            assistant_id=req.assistant_id,
            group_id=req.group_id,
        )
        if anchor_after is None or not self._anchor_state_changed(anchor_before, anchor_after):
            return

        await asyncio.to_thread(
            self.debug_replay_store.add_anchor_version,
            AnchorVersionRecord(
                user_id=req.user_id,
                assistant_id=req.assistant_id,
                group_id=req.group_id,
                product=req.product,
                anchor_content=str(anchor_after.get("anchor_content") or ""),
                word_count=int(anchor_after.get("word_count") or 0),
                fact_extract_seq=seq_info.seq,
                extract_msg_cursor=seq_info.msg_cursor,
                source_log_id=log_id,
                created_at=created_at,
            ),
        )

    async def _get_summary_for_retrieve(self, req: MemoryRetrieveRequest) -> str | None:
        """获取 retrieve 响应中的 summary（anchor_memory）。
        若传了 max_extract_msg_cursor 且 debug_replay_store 可用，则取历史版本快照；
        否则从 memory.db 取 memory_anchor_state 当前状态。
        """
        if self.debug_replay_store is not None and req.max_extract_msg_cursor is not None:
            result = await asyncio.to_thread(
                self.debug_replay_store.get_anchor_version_at_cursor,
                user_id=req.user_id,
                assistant_id=req.assistant_id,
                group_id=req.group_id,
                product=req.product,
                max_extract_msg_cursor=req.max_extract_msg_cursor,
            )
        elif self.memory is not None:
            result = await asyncio.to_thread(
                self.memory.db.get_memory_anchor,
                user_id=req.user_id,
                agent_id=req.assistant_id,
                run_id=req.group_id,
            )
        else:
            result = None
        if result is None:
            return None
        return str(result.get("anchor_content") or "") or None

    async def _get_anchor_state_for_debug(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
    ) -> dict[str, Any] | None:
        if self.debug_replay_store is None:
            return None
        return await asyncio.to_thread(
            self.debug_replay_store.get_memory_anchor_state,
            user_id=user_id,
            assistant_id=assistant_id,
            group_id=group_id,
        )

    async def _embed_for_debug_replay(self, text: str) -> list[float]:
        if self.memory is None:
            return []
        started_at = time.perf_counter()
        try:
            embedding = await asyncio.to_thread(self.memory.embedding_model.embed, text)
        finally:
            record_request_timing("embedding", (time.perf_counter() - started_at) * 1000)
        if not isinstance(embedding, list):
            return []
        return [float(value) for value in embedding]

    def _debug_fact_row_to_memory_item(self, row: dict[str, Any], *, score: float) -> dict[str, Any]:
        created_at = row.get("created_at") or self._now_iso()
        metadata = {
            "memory_layer": row.get("memory_layer") or "fact",
            "memory_type": row.get("memory_type") or "default",
            "fact_extract_seq": int(row.get("fact_extract_seq") or 0),
            "extract_msg_cursor": int(row.get("extract_msg_cursor") or 0),
            "user_id": row.get("user_id"),
            "agent_id": row.get("assistant_id"),
            "run_id": row.get("group_id"),
            "product": row.get("product"),
            "log_id": row.get("source_log_id"),
        }
        return {
            "id": row.get("logical_memory_id"),
            "memory": row.get("content") or "",
            "score": float(score),
            "created_at": created_at,
            "updated_at": created_at,
            "metadata": metadata,
        }

    @staticmethod
    def _anchor_state_changed(before: dict[str, Any] | None, after: dict[str, Any] | None) -> bool:
        def _sig(value: dict[str, Any] | None) -> tuple[str, int, str]:
            if value is None:
                return ("", 0, "")
            return (
                str(value.get("anchor_content") or ""),
                int(value.get("word_count") or 0),
                str(value.get("updated_at") or ""),
            )

        return _sig(before) != _sig(after)

    @staticmethod
    def _cosine_similarity(lhs: list[float], rhs: list[float]) -> float:
        if not lhs or not rhs or len(lhs) != len(rhs):
            return 0.0
        dot = 0.0
        lhs_norm = 0.0
        rhs_norm = 0.0
        for left, right in zip(lhs, rhs):
            left_f = float(left)
            right_f = float(right)
            dot += left_f * right_f
            lhs_norm += left_f * left_f
            rhs_norm += right_f * right_f
        if lhs_norm <= 0.0 or rhs_norm <= 0.0:
            return 0.0
        return dot / (math.sqrt(lhs_norm) * math.sqrt(rhs_norm))

    async def _retrieve_timeline_memories(
        self,
        *,
        query: str,
        user_id: str,
        agent_id: str | None,
        run_id: str | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        """只查 timeline layer, 供 retrieve_type=timeline 或混合检索使用。"""
        if self.memory is None:
            return []
        response = await self.memory.search(
            query=query,
            user_id=user_id,
            agent_id=agent_id,
            run_id=run_id,
            limit=top_k,
            rerank=False,
            filters={"memory_layer": "timeline"},
        )
        return response.get("results", [])

    def _merge_retrieve_results(
        self,
        fact_memories: list[dict[str, Any]],
        timeline_memories: list[dict[str, Any]],
        top_k: int,
    ) -> list[dict[str, Any]]:
        """把 fact 和 timeline 结果合并后按分数优先, 时间次之做简单排序。"""
        combined = fact_memories + timeline_memories
        def _sort_key(item: dict[str, Any]) -> tuple[float, int]:
            score = item.get("score")
            ts = self._parse_iso_ts(item.get("created_at") or item.get("updated_at"))
            return (float(score) if score is not None else 0.0, ts if ts is not None else 0)

        combined.sort(key=_sort_key, reverse=True)
        return combined[:top_k]

    def _timeline_enabled(self, product: str) -> bool:
        """判断指定产品是否开启 timeline memory 能力。"""
        timeline_conf = get_timeline_conf()
        if timeline_conf is None or not timeline_conf.enabled:
            return False
        product_conf = get_timeline_product_conf(product)
        if product_conf is None:
            return False
        return product_conf.enabled

    def _get_timeline_fact_threshold(self, product: str) -> int:
        """读取 timeline 触发阈值, 优先取产品级配置。"""
        timeline_conf = get_timeline_conf()
        if timeline_conf is None:
            return 0
        default_threshold = timeline_conf.default_fact_threshold
        product_conf = get_timeline_product_conf(product)
        if product_conf is None:
            return default_threshold
        return product_conf.fact_threshold

    def _get_timeline_fact_fetch_limit(self) -> int:
        """限制单次回看 fact 的数量, 避免 checkpoint 缺失时一次拉取过多。"""
        timeline_conf = get_timeline_conf()
        if timeline_conf is None:
            return 1000
        return timeline_conf.fact_fetch_limit

    def _now_iso(self) -> str:
        """统一生成 UTC 时间，作为 timeline 节点的业务时间。"""
        return datetime.now(timezone.utc).isoformat()

    def _format_facts_for_timeline_prompt(self, facts: list[dict[str, Any]]) -> str:
        """把新增 fact 转成 summary prompt 的输入文本, 保留时间上下文。"""
        lines = []
        for fact in facts:
            created_at = fact.get("created_at") or ""
            memory = fact.get("memory") or fact.get("text") or ""
            if not memory:
                continue
            lines.append(f"- [{created_at}] {memory}")
        return "\n".join(lines)

    def _fact_is_after_checkpoint(
        self,
        fact: dict[str, Any],
        *,
        last_created_at: str | None,
        last_fact_id: str | None,
    ) -> bool:
        """判断单条 fact 是否位于 checkpoint 之后, 先比时间, 再用 fact id 打破同秒并列。"""
        if not last_created_at:
            return True
        fact_created_at = str(fact.get("created_at") or "")
        fact_id = str(fact.get("id") or "")
        fact_ts = self._parse_iso_ts(fact_created_at)
        checkpoint_ts = self._parse_iso_ts(last_created_at)
        if fact_ts is not None and checkpoint_ts is not None:
            if fact_ts > checkpoint_ts:
                return True
            if fact_ts < checkpoint_ts:
                return False
        else:
            if fact_created_at > last_created_at:
                return True
            if fact_created_at < last_created_at:
                return False
        if not last_fact_id:
            return False
        return fact_id > last_fact_id

    async def _retrieve_new_facts_since_checkpoint(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        checkpoint: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        """只回看 checkpoint 之后新增的 fact, 作为下一条 timeline 的候选输入。"""
        if self.memory is None:
            return []

        filters: dict[str, Any] = {"memory_layer": "fact"}
        last_created_at = None if checkpoint is None else checkpoint.get("last_consumed_fact_created_at")
        last_fact_id = None if checkpoint is None else checkpoint.get("last_consumed_fact_id")
        if last_created_at:
            filters["created_at"] = {"gte": last_created_at}

        response = await self.memory.get_all(
            user_id=user_id,
            agent_id=assistant_id,
            run_id=group_id,
            filters=filters,
            limit=self._get_timeline_fact_fetch_limit(),
        )
        facts = response.get("results", [])
        filtered = [
            fact
            for fact in facts
            if self._fact_is_after_checkpoint(
                fact,
                last_created_at=last_created_at,
                last_fact_id=last_fact_id,
            )
        ]
        filtered.sort(key=lambda item: (item.get("created_at") or "", str(item.get("id") or "")))
        return filtered

    async def _generate_timeline_summary_text(
        self,
        *,
        facts: list[dict[str, Any]],
        user_id: str,
        assistant_id: str,
        group_id: str | None,
    ) -> str:
        """基于一段新增 fact 调用 LLM, 生成一条 timeline 节点文本。"""
        if self.memory is None:
            raise RuntimeError("mem0 runtime 尚未初始化。")
        fact_lines = self._format_facts_for_timeline_prompt(facts)
        response = await asyncio.to_thread(
            self.memory.llm.generate_response,
            messages=[
                {"role": "system", "content": self.timeline_prompt},
                {"role": "user", "content": f"Facts:\n{fact_lines}"},
            ],
            llm_log_context={
                "user_id": user_id,
                "agent_id": assistant_id,
                "run_id": group_id,
                "stage": "timeline_memory",
            },
        )
        summary_text = remove_code_blocks(response).strip()
        if not summary_text:
            raise ValueError("timeline summary 生成结果为空。")
        return summary_text

    async def _create_system_timeline_memory(
        self,
        *,
        req: MemoryRequest,
        summary_text: str,
        facts: list[dict[str, Any]],
    ) -> None:
        """把系统生成的 timeline 节点双写到向量库和业务表, 并推进 checkpoint。"""
        if self.memory is None or self.timeline_store is None:
            return

        timeline_id = str(uuid.uuid4())
        generated_at = self._now_iso()
        source_fact_ids = [str(item.get("id") or "") for item in facts if item.get("id")]

        await self.memory.create_timeline_memory(
            timeline_id=timeline_id,
            display_content=summary_text,
            user_id=req.user_id,
            agent_id=req.assistant_id,
            run_id=req.group_id,
            product=req.product,
            raw_content=summary_text,
            generated_at=generated_at,
        )
        try:
            await self.timeline_store.create_timeline_memory(
                timeline_memory_id=timeline_id,
                user_id=req.user_id,
                assistant_id=req.assistant_id,
                group_id=req.group_id,
                product=req.product,
                raw_content=summary_text,
                display_content=summary_text,
                generated_at=generated_at,
                updated_at=None,
                source_type="system",
                source_fact_ids=source_fact_ids,
            )
        except Exception:
            await self.memory.delete_timeline_memory(timeline_id=timeline_id)
            raise

        last_fact = facts[-1]
        try:
            # 只有 checkpoint 推进成功, 这批 fact 才算真正被 timeline 消费过。
            await self.timeline_store.upsert_checkpoint(
                user_id=req.user_id,
                assistant_id=req.assistant_id,
                group_id=req.group_id,
                last_timeline_memory_id=timeline_id,
                last_generated_at=generated_at,
                last_consumed_fact_created_at=last_fact.get("created_at"),
                last_consumed_fact_id=str(last_fact.get("id") or ""),
                updated_at=generated_at,
            )
        except Exception:
            try:
                await self.timeline_store.delete_timeline_memory(timeline_memory_id=timeline_id)
            except Exception as exc:
                self._alert_runtime_exception(
                    title="Timeline 回滚异常报警",
                    exc=exc,
                    dedupe_key=f"runtime:timeline_sqlite_rollback:{type(exc).__name__}",
                    scope_key=timeline_id,
                    context={
                        "timeline_memory_id": timeline_id,
                        "stage": "timeline_checkpoint_sqlite_rollback",
                    },
                )
                logger.exception("rollback timeline sqlite after checkpoint failure failed timeline_memory_id=%s", timeline_id)
            try:
                await self.memory.delete_timeline_memory(timeline_id=timeline_id)
            except Exception as exc:
                self._alert_runtime_exception(
                    title="Timeline 回滚异常报警",
                    exc=exc,
                    dedupe_key=f"runtime:timeline_vector_rollback:{type(exc).__name__}",
                    scope_key=timeline_id,
                    context={
                        "timeline_memory_id": timeline_id,
                        "stage": "timeline_checkpoint_vector_rollback",
                    },
                )
                logger.exception("rollback timeline vector after checkpoint failure failed timeline_memory_id=%s", timeline_id)
            raise

    async def _maybe_generate_timeline(self, *, req: MemoryRequest) -> None:
        """按产品开关和新增 fact 阈值决定是否同步生成一条新的 timeline memory。"""
        if not self._timeline_enabled(req.product):
            return
        if self.timeline_store is None or self.memory is None or not self.timeline_prompt:
            return

        checkpoint = await self.timeline_store.get_checkpoint(
            user_id=req.user_id,
            assistant_id=req.assistant_id,
            group_id=req.group_id,
        )
        new_facts = await self._retrieve_new_facts_since_checkpoint(
            user_id=req.user_id,
            assistant_id=req.assistant_id,
            group_id=req.group_id,
            checkpoint=checkpoint,
        )
        threshold = self._get_timeline_fact_threshold(req.product)
        if len(new_facts) < threshold:
            return

        summary_text = await self._generate_timeline_summary_text(
            facts=new_facts,
            user_id=req.user_id,
            assistant_id=req.assistant_id,
            group_id=req.group_id,
        )
        await self._create_system_timeline_memory(req=req, summary_text=summary_text, facts=new_facts)

    async def timeline_list(self, req: TimelineListRequest) -> TimelineListResponse:
        """返回用户侧 timeline 列表, 按 generated_at 倒序展示。"""
        if self.timeline_store is None:
            raise ValueError("timeline memory 未启用。")
        if bool(req.cursor_generated_at) != bool(req.cursor_timeline_memory_id):
            raise ValueError("cursor_generated_at 和 cursor_timeline_memory_id 必须同时传或同时不传。")
        items = await self.timeline_store.list_timeline_memories(
            user_id=req.user_id,
            assistant_id=req.assistant_id,
            group_id=req.group_id,
            product=req.product,
            limit=req.limit,
            cursor_generated_at=req.cursor_generated_at,
            cursor_timeline_memory_id=req.cursor_timeline_memory_id,
        )
        next_cursor_generated_at = None
        next_cursor_timeline_memory_id = None
        if len(items) == req.limit:
            last_item = items[-1]
            next_cursor_generated_at = last_item["generated_at"]
            next_cursor_timeline_memory_id = last_item["timeline_memory_id"]
        return TimelineListResponse(
            items=[TimelineItem(**item) for item in items],
            next_cursor_generated_at=next_cursor_generated_at,
            next_cursor_timeline_memory_id=next_cursor_timeline_memory_id,
        )

    async def timeline_create(self, req: TimelineCreateRequest) -> TimelineMutationResponse:
        """创建用户手工补充的 timeline 节点, 并同步写入向量检索层。"""
        if self.timeline_store is None or self.memory is None:
            raise ValueError("timeline memory 未启用。")
        timeline_id = str(uuid.uuid4())
        generated_at = self._now_iso()
        await self.memory.create_timeline_memory(
            timeline_id=timeline_id,
            display_content=req.content,
            user_id=req.user_id,
            agent_id=req.assistant_id,
            run_id=req.group_id,
            product=req.product,
            raw_content=req.content,
            generated_at=generated_at,
        )
        try:
            await self.timeline_store.create_timeline_memory(
                timeline_memory_id=timeline_id,
                user_id=req.user_id,
                assistant_id=req.assistant_id,
                group_id=req.group_id,
                product=req.product,
                raw_content=req.content,
                display_content=req.content,
                generated_at=generated_at,
                updated_at=None,
                source_type="manual",
                source_fact_ids=[],
            )
        except Exception:
            await self.memory.delete_timeline_memory(timeline_id=timeline_id)
            raise
        return TimelineMutationResponse(timeline_memory_id=timeline_id)

    async def timeline_update(self, req: TimelineUpdateRequest) -> TimelineMutationResponse:
        """只更新用户可编辑的 display_content, raw_content 保留原始生成内容。"""
        if self.timeline_store is None or self.memory is None:
            raise ValueError("timeline memory 未启用。")
        existing = await self.timeline_store.get_timeline_memory(timeline_memory_id=req.timeline_memory_id)
        if existing is None:
            raise ValueError(f"timeline 不存在: {req.timeline_memory_id}")
        await self.memory.update_timeline_memory(
            timeline_id=req.timeline_memory_id,
            display_content=req.display_content,
            raw_content=existing["raw_content"],
        )
        updated_at = self._now_iso()
        success = await self.timeline_store.update_timeline_memory_display(
            timeline_memory_id=req.timeline_memory_id,
            display_content=req.display_content,
            updated_at=updated_at,
        )
        if not success:
            await self.memory.update_timeline_memory(
                timeline_id=req.timeline_memory_id,
                display_content=existing["display_content"],
                raw_content=existing["raw_content"],
            )
            raise ValueError(f"timeline 不存在: {req.timeline_memory_id}")
        return TimelineMutationResponse(timeline_memory_id=req.timeline_memory_id)

    async def timeline_delete(self, req: TimelineDeleteRequest) -> TimelineMutationResponse:
        """删除用户侧 timeline 节点, 并在向量删除失败时尽量回补业务表记录。"""
        if self.timeline_store is None or self.memory is None:
            raise ValueError("timeline memory 未启用。")
        existing = await self.timeline_store.get_timeline_memory(timeline_memory_id=req.timeline_memory_id)
        if existing is None:
            raise ValueError(f"timeline 不存在: {req.timeline_memory_id}")
        deleted = await self.timeline_store.delete_timeline_memory(timeline_memory_id=req.timeline_memory_id)
        if not deleted:
            raise ValueError(f"timeline 不存在: {req.timeline_memory_id}")
        try:
            await self.memory.delete_timeline_memory(timeline_id=req.timeline_memory_id)
        except Exception:
            await self.timeline_store.create_timeline_memory(
                timeline_memory_id=req.timeline_memory_id,
                user_id=existing["user_id"],
                assistant_id=existing["assistant_id"],
                group_id=existing["group_id"],
                product=existing["product"],
                raw_content=existing["raw_content"],
                display_content=existing["display_content"],
                generated_at=existing["generated_at"],
                updated_at=existing["updated_at"],
                source_type=existing["source_type"],
                source_fact_ids=existing["source_fact_ids"],
            )
            raise
        return TimelineMutationResponse(timeline_memory_id=req.timeline_memory_id)

    def _prepare_dirs(self) -> None:
        """提前创建运行期依赖目录, 避免首个请求时再暴露路径问题。"""
        history_provider = self._get_history_store_provider()
        history_db_path = self._resolve_history_sqlite_db_path()
        if history_provider == "sqlite" and history_db_path is not None:
            history_db_path.parent.mkdir(parents=True, exist_ok=True)

        log_dir = resolve_conf_path(getattr(conf.server, "log_dir", None))
        if log_dir is not None:
            log_dir.mkdir(parents=True, exist_ok=True)

        qdrant_path = resolve_conf_path(getattr(conf.mem0.vector_store.config, "path", None))
        if qdrant_path is not None:
            qdrant_path.mkdir(parents=True, exist_ok=True)

        timeline_conf = get_timeline_conf()
        if timeline_conf is not None and timeline_conf.enabled:
            timeline_provider = self._get_timeline_store_provider(timeline_conf)
            timeline_db_path = self._resolve_timeline_sqlite_db_path(timeline_conf)
            if timeline_provider == "sqlite" and timeline_db_path is not None:
                timeline_db_path.parent.mkdir(parents=True, exist_ok=True)

    def _init_timeline_components(self) -> None:
        """初始化 timeline 的 prompt 和本地业务存储。"""
        timeline_conf = get_timeline_conf()
        if timeline_conf is None or not timeline_conf.enabled:
            self.timeline_prompt = ""
            self.timeline_store = None
            return

        self.timeline_prompt = self._read_prompt(timeline_conf.summary_prompt_file)
        timeline_provider = self._get_timeline_store_provider(timeline_conf)
        timeline_db_path = self._resolve_timeline_sqlite_db_path(timeline_conf)
        timeline_mysql_conf = self._build_timeline_mysql_conf(timeline_conf)
        if timeline_provider == "sqlite" and timeline_db_path is None:
            raise ValueError("timeline sqlite 模式下未配置 db_path。")
        self.timeline_store = TimelineStore(
            provider=timeline_provider,
            sqlite_db_path=None if timeline_db_path is None else str(timeline_db_path),
            mysql_conf=timeline_mysql_conf,
        )

    def _init_fact_seq_store(self) -> None:
        """初始化独立的 fact_extract_seq 计数器, 不依赖 timeline 配置。"""
        timeline_conf = get_timeline_conf()
        if timeline_conf is not None and timeline_conf.enabled:
            # timeline 已启用时, 复用 timeline 的 DB (counter 表已在其中)
            provider = self._get_timeline_store_provider(timeline_conf)
            sqlite_db_path = self._resolve_timeline_sqlite_db_path(timeline_conf)
            mysql_conf = self._build_timeline_mysql_conf(timeline_conf)
        else:
            # 无 timeline 时, 使用 history DB
            provider = self._get_history_store_provider()
            sqlite_db_path = self._resolve_history_sqlite_db_path()
            mysql_conf = self._build_fact_seq_mysql_conf()
        self.fact_seq_store = FactSeqStore(
            provider=provider,
            sqlite_db_path=None if sqlite_db_path is None else str(sqlite_db_path),
            mysql_conf=mysql_conf,
        )

    def _init_debug_replay_store(self) -> None:
        """初始化调试回放版本存储。"""
        debug_replay_conf = get_debug_replay_conf()
        if debug_replay_conf is None or not debug_replay_conf.enabled:
            self.debug_replay_store = None
            return

        provider = self._get_history_store_provider()
        if provider != "sqlite":
            raise ValueError("debug_replay.enabled=true 仅支持 mem0.history_store.provider=sqlite。")

        sqlite_db_path = self._resolve_history_sqlite_db_path()
        if sqlite_db_path is None:
            raise ValueError("debug_replay.enabled=true 时必须配置 history sqlite db_path。")

        self.debug_replay_store = DebugReplayStore(str(sqlite_db_path))
        logger.info("debug replay store enabled db_path=%s", sqlite_db_path)

    def _build_fact_seq_mysql_conf(self) -> dict[str, Any] | None:
        """从 history_store.mysql 配置中构建 fact_seq 所需的 mysql_conf。"""
        history_store = getattr(conf.mem0, "history_store", None)
        mysql_conf = getattr(history_store, "mysql", None) if history_store is not None else None
        if mysql_conf is None:
            return None
        return {
            "host_master": mysql_conf.host_master,
            "host_slave": mysql_conf.host_slave,
            "port": int(mysql_conf.port),
            "username": mysql_conf.username,
            "password": mysql_conf.password,
            "db_name": mysql_conf.db_name,
            "pool_size": int(mysql_conf.pool_size),
        }

    def _sanitize_process_env(self) -> None:
        """mem0 源码中 对于OPENROUTER_API_KEY 环境变量会有更高优先级的处理, 手动忽略"""
        if os.environ.get("OPENROUTER_API_KEY"):
            logger.warning("检测到 OPENROUTER_API_KEY，light_memory 将忽略它，强制走 CONF_FILE 中配置的 LLM 网关。")
            os.environ.pop("OPENROUTER_API_KEY", None)
        if os.environ.get("OPENROUTER_API_BASE"):
            os.environ.pop("OPENROUTER_API_BASE", None)

    def _validate_mem0_import_source(self) -> None:
        pyproject_path = PROJECT_ROOT / "pyproject.toml"
        with pyproject_path.open("rb") as fp:
            pyproject = tomllib.load(fp)

        dep_conf = pyproject["tool"]["poetry"]["dependencies"]["mem0ai"]
        expected_root = (PROJECT_ROOT / dep_conf["path"]).resolve()
        expected_pkg_dir = (expected_root / "mem0").resolve()
        current_mem0_file = Path(mem0.__file__).resolve()

        if current_mem0_file.parent != expected_pkg_dir:
            raise RuntimeError(
                "当前导入的 mem0 来源不正确，light_memory 只能使用 pyproject.toml 中声明的 Poetry path dependency。\n"
                f"当前 mem0: {current_mem0_file}\n"
                f"期望 mem0: {expected_pkg_dir}\n"
                "请使用 `CONF_FILE=configs/light_memory.dev.real.toml poetry run python server.py` 启动。"
            )

    def _read_prompt(self, prompt_file: str) -> str:
        prompt_path = resolve_conf_path(prompt_file)
        if prompt_path is None or not prompt_path.exists():
            raise FileNotFoundError(f"prompt 文件不存在: {prompt_path}")
        return prompt_path.read_text(encoding="utf-8").strip()

    def _read_memory_anchor_prompt(self) -> str | None:
        memory_anchor_conf = getattr(conf, "memory_anchor", None)
        if memory_anchor_conf is None or not bool(getattr(memory_anchor_conf, "enabled", False)):
            return None
        prompt_file = getattr(memory_anchor_conf, "prompt_file", None) if memory_anchor_conf is not None else None
        normalized_prompt_file = str(prompt_file or "").strip()
        if not normalized_prompt_file:
            return None
        return self._read_prompt(normalized_prompt_file)

    def _resolve_request_prompt(self, request_prompt: str | None, default_prompt: str) -> str:
        override_prompt = (request_prompt or "").strip()
        if override_prompt:
            return override_prompt
        return default_prompt

    def _prompt_fingerprint(self, prompt: str | None) -> str:
        normalized = (prompt or "").strip()
        digest = hashlib.md5(normalized.encode("utf-8")).hexdigest()[:8]
        return f"len={len(normalized)},md5={digest}"

    def _warn_if_prompt_changed(self, *, log_id: str, fact_prompt: str, update_prompt: str) -> None:
        if self.last_request_fact_prompt is None and self.last_request_update_prompt is None:
            return

        changed_items = []
        if fact_prompt != self.last_request_fact_prompt:
            changed_items.append(
                f"fact_prompt {self._prompt_fingerprint(self.last_request_fact_prompt)} -> {self._prompt_fingerprint(fact_prompt)}"
            )
        if update_prompt != self.last_request_update_prompt:
            changed_items.append(
                f"update_prompt {self._prompt_fingerprint(self.last_request_update_prompt)} -> {self._prompt_fingerprint(update_prompt)}"
            )

        if changed_items:
            logger.warning(
                "prompt changed between write requests log_id=%s changes=%s",
                log_id,
                "; ".join(changed_items),
            )

    def _get_current_mem0_prompts(self) -> tuple[str | None, str | None]:
        if self.memory is None:
            return None, None
        return (
            getattr(self.memory.config, "custom_fact_extraction_prompt", None),
            getattr(self.memory.config, "custom_update_memory_prompt", None),
        )

    def _set_mem0_prompts(self, fact_prompt: str | None, update_prompt: str | None) -> None:
        if self.memory is None:
            return
        self.memory.config.custom_fact_extraction_prompt = fact_prompt
        self.memory.config.custom_update_memory_prompt = update_prompt
        if hasattr(self.memory, "custom_fact_extraction_prompt"):
            self.memory.custom_fact_extraction_prompt = fact_prompt
        if hasattr(self.memory, "custom_update_memory_prompt"):
            self.memory.custom_update_memory_prompt = update_prompt

    def _acquire_history_lock(self) -> None:
        if self._get_history_store_provider() != "sqlite":
            return
        history_db_path = self._resolve_history_sqlite_db_path()
        if history_db_path is None:
            raise ValueError("history sqlite 模式下未配置 db_path。")
        lock_path = Path(f"{history_db_path}.lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.history_lock_fp = lock_path.open("a+")
        try:
            fcntl.flock(self.history_lock_fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.history_lock_fp.close()
            self.history_lock_fp = None
            raise RuntimeError(f"history db 已被其他进程占用: {lock_path}") from exc

    def _release_history_lock(self) -> None:
        if self.history_lock_fp is None:
            return
        try:
            fcntl.flock(self.history_lock_fp.fileno(), fcntl.LOCK_UN)
        finally:
            self.history_lock_fp.close()
            self.history_lock_fp = None

    def _build_mem0_config(self) -> dict[str, Any]:
        memory_anchor_conf = getattr(conf, "memory_anchor", None)
        history_provider = self._get_history_store_provider()
        history_db_path = self._resolve_history_sqlite_db_path()
        vector_config = {
            "collection_name": conf.mem0.vector_store.config.collection_name,
            "embedding_model_dims": conf.mem0.vector_store.config.embedding_model_dims,
            "host": getattr(conf.mem0.vector_store.config, "host", None),
            "port": getattr(conf.mem0.vector_store.config, "port", None),
            "url": getattr(conf.mem0.vector_store.config, "url", None),
            "api_key": getattr(conf.mem0.vector_store.config, "api_key", None),
            "path": self._stringify_path(getattr(conf.mem0.vector_store.config, "path", None)),
            "on_disk": getattr(conf.mem0.vector_store.config, "on_disk", False),
            "collection_config": self._to_plain_python(
                getattr(conf.mem0.vector_store.config, "collection_config", None)
            ),
        }
        llm_config = {
            "api_key": conf.mem0.llm.config.api_key,
            "model": conf.mem0.llm.config.model,
            "openai_base_url": conf.mem0.llm.config.openai_base_url,
            "temperature": getattr(conf.mem0.llm.config, "temperature", 1.0),
            "max_tokens": getattr(conf.mem0.llm.config, "max_tokens", 8192),
            "top_p": getattr(conf.mem0.llm.config, "top_p", 0.95),
            "request_response_log_path": self._stringify_path(
                getattr(conf.mem0.llm.config, "request_response_log_path", None)
            ),
        }
        embedder_config = {
            "api_key": conf.mem0.embedder.config.api_key,
            "model": conf.mem0.embedder.config.model,
            "openai_base_url": conf.mem0.embedder.config.openai_base_url,
            "embedding_dims": conf.mem0.embedder.config.embedding_dims,
        }
        mem0_config: dict[str, Any] = {
            "version": "v1.1",
            "custom_fact_extraction_prompt": self.fact_prompt,
            "custom_update_memory_prompt": self.update_prompt,
            "enable_memory_anchor": bool(getattr(memory_anchor_conf, "enabled", False)),
            "custom_memory_anchor_prompt": self.memory_anchor_prompt,
            "inject_current_anchor_word_count": bool(
                getattr(memory_anchor_conf, "inject_current_word_count", False)
            ),
            "memory_anchor_temperature": float(getattr(memory_anchor_conf, "temperature", 0.0)),
            "vector_store": {
                "provider": conf.mem0.vector_store.provider,
                "config": {key: value for key, value in vector_config.items() if value is not None},
            },
            "llm": {
                "provider": conf.mem0.llm.provider,
                "config": llm_config,
            },
            "embedder": {
                "provider": conf.mem0.embedder.provider,
                "config": embedder_config,
            },
        }
        if history_db_path is not None:
            mem0_config["history_db_path"] = str(history_db_path)
        mem0_config["history_store"] = self._build_mem0_history_store_config(
            provider=history_provider,
            sqlite_db_path=history_db_path,
        )
        return mem0_config

    def _get_history_store_provider(self) -> str:
        history_store = getattr(conf.mem0, "history_store", None)
        provider = getattr(history_store, "provider", "sqlite") if history_store is not None else "sqlite"
        normalized = str(provider or "sqlite").strip().lower()
        if normalized not in {"sqlite", "mysql"}:
            raise ValueError(f"mem0.history_store.provider 不支持: {provider}")
        return normalized

    def _resolve_history_sqlite_db_path(self) -> Path | None:
        history_store = getattr(conf.mem0, "history_store", None)
        sqlite_conf = getattr(history_store, "sqlite", None) if history_store is not None else None
        sqlite_db_path = getattr(sqlite_conf, "db_path", None) if sqlite_conf is not None else None
        legacy_db_path = getattr(conf.mem0, "history_db_path", None)
        return resolve_conf_path(sqlite_db_path or legacy_db_path)

    def _build_mem0_history_store_config(self, *, provider: str, sqlite_db_path: Path | None) -> dict[str, Any]:
        history_store = getattr(conf.mem0, "history_store", None)
        mysql_conf = getattr(history_store, "mysql", None) if history_store is not None else None
        result: dict[str, Any] = {
            "provider": provider,
            "sqlite": {
                "db_path": None if sqlite_db_path is None else str(sqlite_db_path),
            },
            "mysql": None,
        }
        if provider == "mysql":
            if mysql_conf is None:
                raise ValueError("mem0.history_store.provider=mysql 时必须配置 mem0.history_store.mysql。")
            result["mysql"] = {
                "host_master": mysql_conf.host_master,
                "host_slave": mysql_conf.host_slave,
                "port": int(mysql_conf.port),
                "username": mysql_conf.username,
                "password": mysql_conf.password,
                "db_name": mysql_conf.db_name,
                "pool_size": int(mysql_conf.pool_size),
            }
        return result

    def _get_timeline_store_provider(self, timeline_conf) -> str:
        store_conf = getattr(timeline_conf, "store", None)
        provider = getattr(store_conf, "provider", "sqlite") if store_conf is not None else "sqlite"
        normalized = str(provider or "sqlite").strip().lower()
        if normalized not in {"sqlite", "mysql"}:
            raise ValueError(f"timeline.store.provider 不支持: {provider}")
        return normalized

    def _resolve_timeline_sqlite_db_path(self, timeline_conf) -> Path | None:
        store_conf = getattr(timeline_conf, "store", None)
        sqlite_conf = getattr(store_conf, "sqlite", None) if store_conf is not None else None
        sqlite_db_path = getattr(sqlite_conf, "db_path", None) if sqlite_conf is not None else None
        return resolve_conf_path(sqlite_db_path or getattr(timeline_conf, "db_path", None))

    def _build_timeline_mysql_conf(self, timeline_conf) -> dict[str, Any] | None:
        store_conf = getattr(timeline_conf, "store", None)
        mysql_conf = getattr(store_conf, "mysql", None) if store_conf is not None else None
        if mysql_conf is None:
            return None
        return {
            "host_master": mysql_conf.host_master,
            "host_slave": mysql_conf.host_slave,
            "port": int(mysql_conf.port),
            "username": mysql_conf.username,
            "password": mysql_conf.password,
            "db_name": mysql_conf.db_name,
            "pool_size": int(mysql_conf.pool_size),
        }

    def _apply_llm_request_timeout(self) -> None:
        """将配置中的 LLM 请求超时注入到 mem0 实例。"""
        if self.memory is None:
            return

        configured_timeout = getattr(conf.mem0.llm.config, "request_timeout_seconds", None)
        if configured_timeout is None:
            return

        timeout_seconds = float(configured_timeout)
        if timeout_seconds <= 0:
            raise ValueError("mem0.llm.config.request_timeout_seconds 必须大于 0。")

        llm = getattr(self.memory, "llm", None)
        if llm is None:
            logger.warning("mem0 llm instance missing, skip request timeout override")
            return

        # 业务决策点：当前只在 light_memory 服务层覆写超时，不改 light-mem0 公共配置模型，
        # 避免把当前服务的配置诉求扩散到依赖层，后续确认有复用价值再上提到 light-mem0。
        llm.request_timeout_seconds = timeout_seconds
        logger.info("configured mem0 llm request timeout seconds=%s", timeout_seconds)

    def _apply_llm_error_alert_callback(self) -> None:
        """将当前服务的告警回调注入到 mem0 LLM 实例。"""
        if self.memory is None:
            return
        alerting_conf = get_alerting_conf()
        if alerting_conf is None or not alerting_conf.enabled:
            return

        llm = getattr(self.memory, "llm", None)
        if llm is None:
            return

        # 业务决策点：报警发送能力由 light_memory 维护，light-mem0 只负责在关键失败点触发 callback，
        # 避免依赖层直接耦合具体通知渠道和服务侧 token。
        llm.error_alert_callback = alert_manager.build_mem0_error_callback()

    def _alert_runtime_exception(
        self,
        *,
        title: str,
        exc: Exception,
        dedupe_key: str,
        scope_key: str | None,
        context: dict[str, Any] | None = None,
        include_traceback: bool = True,
    ) -> None:
        """发送 runtime 侧异常告警。"""
        alert_manager.emit_exception(
            title=title,
            exc=exc,
            dedupe_key=dedupe_key,
            scope_key=scope_key,
            context=context,
            include_traceback=include_traceback,
        )

    def _validate_qdrant_collection(self) -> None:
        if conf.mem0.vector_store.provider != "qdrant":
            return

        client = QdrantClient(**self._build_qdrant_client_kwargs())
        try:
            collection_name = conf.mem0.vector_store.config.collection_name
            collection_exists = False
            if hasattr(client, "collection_exists"):
                collection_exists = client.collection_exists(collection_name)
            else:
                collection_exists = any(
                    item.name == collection_name for item in client.get_collections().collections
                )
            if not collection_exists:
                return

            info = client.get_collection(collection_name=collection_name)
            vector_params = info.config.params.vectors
            if isinstance(vector_params, dict):
                vector_params = next(iter(vector_params.values()))

            expected_dims = int(conf.mem0.vector_store.config.embedding_model_dims)
            actual_dims = int(getattr(vector_params, "size", 0))
            if actual_dims != expected_dims:
                raise RuntimeError(
                    f"qdrant collection 维度不匹配: collection={collection_name}, expected={expected_dims}, actual={actual_dims}"
                )

            distance = str(getattr(vector_params, "distance", "")).lower()
            if distance != "cosine":
                raise RuntimeError(
                    f"qdrant collection distance 必须是 cosine: collection={collection_name}, actual={distance}"
                )
        finally:
            close_fn = getattr(client, "close", None)
            if callable(close_fn):
                close_fn()

    def _build_qdrant_client_kwargs(self) -> dict[str, Any]:
        config = conf.mem0.vector_store.config
        kwargs = {}
        if getattr(config, "url", None):
            kwargs["url"] = config.url
        if getattr(config, "api_key", None):
            kwargs["api_key"] = config.api_key
        if getattr(config, "host", None) and getattr(config, "port", None):
            kwargs["host"] = config.host
            kwargs["port"] = config.port
        if not kwargs:
            path = self._stringify_path(getattr(config, "path", None))
            if path is None:
                raise ValueError("qdrant 未配置 host/port、url/api_key 或 path。")
            kwargs["path"] = path
        return kwargs

    async def _close_memory(self) -> None:
        memory = self.memory
        if memory is None:
            return

        history_store = getattr(memory, "db", None)
        if history_store is not None:
            async_close_fn = getattr(history_store, "aclose", None)
            if callable(async_close_fn):
                await async_close_fn()
            else:
                close_fn = getattr(history_store, "close", None)
                if callable(close_fn):
                    await asyncio.to_thread(close_fn)

        vector_client = getattr(getattr(memory, "vector_store", None), "client", None)
        if vector_client is not None:
            close_fn = getattr(vector_client, "close", None)
            if callable(close_fn):
                await asyncio.to_thread(close_fn)

        telemetry_client = getattr(getattr(memory, "_telemetry_vector_store", None), "client", None)
        if telemetry_client is not None:
            close_fn = getattr(telemetry_client, "close", None)
            if callable(close_fn):
                await asyncio.to_thread(close_fn)

    def _build_messages(self, msgs, user_name: str | None, bot_name: str | None) -> list[dict[str, Any]]:
        messages = []
        for msg in msgs:
            item = {
                "role": msg.role,
                "content": msg.text,
            }
            speaker_name = None
            if msg.role == "user":
                speaker_name = user_name
            elif msg.role == "assistant":
                speaker_name = bot_name
            if speaker_name:
                item["name"] = speaker_name
            messages.append(item)
        return messages

    async def _next_fact_extract_seq(self, req: MemoryRequest) -> FactSeqInfo:
        """为当前 session + product 分配本次 fact 提取序号和消息游标。"""
        if self.fact_seq_store is None:
            return FactSeqInfo(seq=1, msg_cursor=len(req.msgs))

        msg_count = len(req.msgs)
        async with self.fact_extract_seq_lock:
            current = await self.fact_seq_store.get_fact_extract_seq(
                user_id=req.user_id,
                assistant_id=req.assistant_id,
                group_id=req.group_id,
                product=req.product,
            )
            initial_seq = 1
            if current is None and await self._has_legacy_fact_memories(req):
                # 兼容历史 fact：老数据没有 fact_extract_seq 时，新链路从 2 开始。
                initial_seq = 2
            return await self.fact_seq_store.next_fact_extract_seq(
                user_id=req.user_id,
                assistant_id=req.assistant_id,
                group_id=req.group_id,
                product=req.product,
                initial_seq=initial_seq,
                msg_count=msg_count,
                updated_at=self._now_iso(),
            )

    async def _has_legacy_fact_memories(self, req: MemoryRequest) -> bool:
        """探测当前 session 是否已有历史 fact，供首次分配提取序号时兼容旧数据。"""
        if self.memory is None:
            return False

        try:
            response = await self.memory.get_all(
                user_id=req.user_id,
                agent_id=req.assistant_id,
                run_id=req.group_id,
                filters={"product": req.product, "memory_layer": "fact"},
                limit=1,
            )
            if response.get("results"):
                return True

            # 兼容更早期未打 fact layer 的老数据。
            fallback_response = await self.memory.get_all(
                user_id=req.user_id,
                agent_id=req.assistant_id,
                run_id=req.group_id,
                filters={"product": req.product},
                limit=1,
            )
            return bool(fallback_response.get("results"))
        except Exception:
            logger.exception(
                "probe legacy fact memories failed, fallback to initial fact_extract_seq=2 "
                "user_id=%s assistant_id=%s group_id=%s product=%s",
                req.user_id,
                req.assistant_id,
                req.group_id,
                req.product,
            )
            return True

    def _build_metadata(self, req: MemoryRequest, log_id: str, fact_extract_seq: int, extract_msg_cursor: int = 0) -> dict[str, Any]:
        """组装写入 mem0 的 fact metadata, 明确标记为 fact layer。"""
        return {
            "product": req.product,
            "assistant_id": req.assistant_id,
            "group_id": req.group_id,
            "user_name": req.user_name,
            "bot_name": req.bot_name,
            "bot_prompt": req.bot_prompt,
            "fact_input_mode": self._resolve_fact_input_mode(req),
            "fact_extract_seq": fact_extract_seq,
            "extract_msg_cursor": extract_msg_cursor,
            "memory_layer": "fact",
            "memory_type": "default",
            "log_id": log_id,
            "runtime_key": conf.runtime.runtime_key,
        }

    def _resolve_fact_input_mode(self, req: MemoryRequest) -> str:
        """区分普通 role 输入和 flip_chat 输入, 便于 mem0 内部走不同推理链路。"""
        bot_prompt = (req.bot_prompt or "").strip()
        if bot_prompt:
            return "flip_chat"
        return "role"

    def _to_memory_item(self, item: dict[str, Any], user_name: str | None, bot_name: str | None) -> MemoryItem:
        """把 mem0 / timeline 原始结果统一转成接口响应结构。"""
        metadata = item.get("metadata") or {}
        role = item.get("role") or metadata.get("role") or "user"
        sender_id = item.get("actor_id") or metadata.get("actor_id")
        content = item.get("memory") or item.get("text") or ""
        keywords = metadata.get("keywords") or item.get("keywords")
        return MemoryItem(
            memory_id=str(item.get("id") or item.get("memory_id") or ""),
            sender_id=sender_id,
            role=role,
            content=content,
            memory_layer=metadata.get("memory_layer", ""),
            memory_type=metadata.get("memory_type", "default"),
            formatted=self._format_memory_line(content, role, sender_id, user_name, bot_name),
            score=item.get("score") or 0.0,
            ts_ms=self._parse_iso_ts(item.get("created_at") or item.get("updated_at")),
            show_content=metadata.get("raw_content"),
            keywords=keywords if isinstance(keywords, list) else None,
        )

    def _format_memory_line(
        self,
        content: str,
        role: str,
        sender_id: str | None,
        user_name: str | None,
        bot_name: str | None,
    ) -> str:
        """给记忆补齐一个稳定的说话人前缀, 便于直接拼进 prompt。"""
        speaker = sender_id
        if not speaker and role == "user":
            speaker = user_name or "user"
        elif not speaker and role == "assistant":
            speaker = bot_name or "assistant"
        elif not speaker:
            speaker = role
        return f"{speaker}: {content}"

    def _build_query_from_msgs(self, msgs) -> str:
        """当调用方没传 query 时, 用原始消息内容兜底构造检索 query。"""
        return "\n".join(msg.text.strip() for msg in msgs if msg.text and msg.text.strip())

    def _parse_iso_ts(self, value: str | None) -> int | None:
        """把 ISO 时间统一转成毫秒时间戳, 兼容末尾为 Z 的格式。"""
        if not value:
            return None
        normalized = value.replace("Z", "+00:00")
        try:
            return int(datetime.fromisoformat(normalized).timestamp() * 1000)
        except ValueError:
            return None

    def _get_log_id(self, log_id: str | None) -> str:
        return log_id or f"light-memory-{uuid.uuid4().hex[:12]}"

    def _stringify_path(self, path_value: str | None) -> str | None:
        path = resolve_conf_path(path_value)
        if path is None:
            return None
        return str(path)

    def _to_plain_python(self, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, SimpleNamespace):
            return {key: self._to_plain_python(item) for key, item in vars(value).items()}
        if isinstance(value, dict):
            return {key: self._to_plain_python(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._to_plain_python(item) for item in value]
        if isinstance(value, tuple):
            return tuple(self._to_plain_python(item) for item in value)
        return value

    async def _enrich_keywords(self, results: list[dict[str, Any]], req: Any) -> None:
        """调用 highlight-api 获取关键词，成功则写入 qdrant payload，失败则报警不阻塞。"""
        conf = get_highlight_api_conf()
        if conf is None or not conf.enabled:
            return

        # 只处理 ADD/UPDATE 事件（DELETE 没有内容）
        items = [r for r in results if r.get("event") in ("ADD", "UPDATE") and r.get("memory")]
        if not items:
            return

        texts = [r["memory"] for r in items]
        try:
            async with httpx.AsyncClient(timeout=conf.timeout_seconds) as client:
                resp = await client.post(
                    f"{conf.base_url.rstrip('/')}/extract-keywords",
                    json={"texts": texts},
                )
                resp.raise_for_status()
                keywords_list: list[list[str]] = resp.json().get("results", [])
        except Exception as exc:
            self._alert_runtime_exception(
                title="highlight-api 关键词提取失败报警",
                exc=exc,
                dedupe_key=f"runtime:highlight_api_failed:{type(exc).__name__}",
                scope_key=build_default_log_id(req),
                context={
                    "user_id": req.user_id,
                    "assistant_id": req.assistant_id,
                    "group_id": req.group_id,
                    "product": req.product,
                    "stage": "highlight_api_enrich_keywords",
                },
            )
            logger.warning(
                "highlight-api call failed, keywords skipped user_id=%s: %s",
                req.user_id, exc,
            )
            return

        # 写入 qdrant payload
        try:
            vector_store = self.memory.vector_store  # type: ignore[union-attr]
            for item, keywords in zip(items, keywords_list):
                memory_id = str(item.get("id") or "")
                if not memory_id or not keywords:
                    continue
                vector_store.client.set_payload(
                    collection_name=vector_store.collection_name,
                    payload={"keywords": keywords},
                    points=[memory_id],
                )
                item["keywords"] = keywords
        except Exception as exc:
            logger.warning("Failed to write keywords to qdrant: %s", exc)


runtime = Mem0Runtime()
