from __future__ import annotations

from copy import deepcopy
from typing import Any


class MemoryState:
    def __init__(self) -> None:
        self._memories: dict[str, dict[str, Any]] = {}
        self._next_id = 1
        self.history: list[dict[str, Any]] = []

    def add_initial_memory(self, *, memory_id: str, text: str, embedding: list[float], round_index: int) -> None:
        self._memories[memory_id] = {
            "id": memory_id,
            "text": text,
            "embedding": list(embedding),
            "created_round": round_index,
            "updated_round": round_index,
            "deleted": False,
        }
        self._bump_next_id(memory_id)

    def list_active_memories(self) -> list[dict[str, Any]]:
        return [deepcopy(memory) for memory in self._memories.values() if not memory.get("deleted")]

    def snapshot(self) -> list[dict[str, Any]]:
        return self.list_active_memories()

    def apply_actions(
        self,
        actions: list[dict[str, Any]],
        *,
        embeddings_by_text: dict[str, list[float]],
        round_index: int,
    ) -> list[dict[str, Any]]:
        applied: list[dict[str, Any]] = []
        for action in actions:
            event = str(action.get("event", "")).upper()
            payload = dict(action)
            if event == "ADD":
                requested_memory_id = str(payload.get("id", "")).strip()
                memory_id = requested_memory_id or self._allocate_id()
                text = str(payload.get("text", "")).strip()
                if not text:
                    continue
                self._memories[memory_id] = {
                    "id": memory_id,
                    "text": text,
                    "embedding": list(embeddings_by_text.get(text, [])),
                    "created_round": round_index,
                    "updated_round": round_index,
                    "deleted": False,
                }
                payload["id"] = memory_id
                self._bump_next_id(memory_id)
            elif event == "UPDATE":
                memory_id = str(payload.get("id", "")).strip()
                if memory_id not in self._memories:
                    continue
                text = str(payload.get("text", "")).strip()
                if not text:
                    continue
                self._memories[memory_id]["text"] = text
                self._memories[memory_id]["embedding"] = list(embeddings_by_text.get(text, []))
                self._memories[memory_id]["updated_round"] = round_index
            elif event == "DELETE":
                memory_id = str(payload.get("id", "")).strip()
                if memory_id not in self._memories:
                    continue
                self._memories[memory_id]["deleted"] = True
                self._memories[memory_id]["updated_round"] = round_index
            elif event == "NONE":
                memory_id = str(payload.get("id", "")).strip()
                if memory_id in self._memories:
                    self._memories[memory_id]["updated_round"] = round_index
            else:
                continue
            history_item = deepcopy(payload)
            history_item["round_index"] = round_index
            self.history.append(history_item)
            applied.append(payload)
        return applied

    def restore_from_snapshot(self, snapshot: list[dict[str, Any]]) -> None:
        self._memories.clear()
        for item in snapshot:
            mid = str(item.get("id", "")).strip()
            if not mid:
                continue
            self._memories[mid] = deepcopy(item)
            self._bump_next_id(mid)

    def _allocate_id(self) -> str:
        while True:
            memory_id = f"m{self._next_id}"
            self._next_id += 1
            if memory_id not in self._memories:
                return memory_id

    def _bump_next_id(self, memory_id: str) -> None:
        if memory_id.startswith("m") and memory_id[1:].isdigit():
            self._next_id = max(self._next_id, int(memory_id[1:]) + 1)
