from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from relic_backend.db.models import RelicProfileRecord, ToolDefinitionRecord
from relic_backend.domain.relic_catalog import RelicProfile, ToolDefinition


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CatalogRepository:
    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory

    def list_relic_profiles(self) -> list[RelicProfile]:
        with self._session_factory() as db:
            stmt = select(RelicProfileRecord).order_by(RelicProfileRecord.relic_id.asc())
            return [self._to_profile(item) for item in db.scalars(stmt)]

    def get_relic_profile(self, relic_id: str) -> RelicProfile | None:
        with self._session_factory() as db:
            item = db.get(RelicProfileRecord, relic_id)
            if item is None:
                return None
            return self._to_profile(item)

    def find_relic_by_name_or_keyword(self, name: str) -> RelicProfile | None:
        """通过名字或关键词查找文物（模糊匹配）

        Args:
            name: 文物名称或关键词

        Returns:
            匹配的文物，如果没有找到返回 None
        """
        normalized_name = name.strip().lower()
        if not normalized_name:
            return None

        with self._session_factory() as db:
            # 先尝试精确匹配 name
            stmt = select(RelicProfileRecord).where(RelicProfileRecord.name == name)
            item = db.scalar(stmt)
            if item is not None:
                return self._to_profile(item)

            # 尝试通过 keywords 匹配
            all_relics = db.scalars(select(RelicProfileRecord)).all()
            for relic in all_relics:
                # 检查名字是否包含搜索词
                if normalized_name in relic.name.lower():
                    return self._to_profile(relic)

                # 检查关键词
                keywords = _parse_json_list(relic.keywords_json)
                for keyword in keywords:
                    if normalized_name in keyword.lower() or keyword.lower() in normalized_name:
                        return self._to_profile(relic)

            return None

    def get_unknown_relic_profile(self) -> RelicProfile | None:
        with self._session_factory() as db:
            stmt = (
                select(RelicProfileRecord)
                .where(RelicProfileRecord.is_unknown.is_(True))
                .order_by(RelicProfileRecord.relic_id.asc())
                .limit(1)
            )
            item = db.scalar(stmt)
            if item is None:
                return None
            return self._to_profile(item)

    def list_tool_definitions(self) -> list[ToolDefinition]:
        with self._session_factory() as db:
            stmt = select(ToolDefinitionRecord).order_by(ToolDefinitionRecord.tool_id.asc())
            return [
                ToolDefinition(
                    tool_id=item.tool_id,
                    name=item.name,
                    command=item.command,
                    description=item.description,
                    example=item.example,
                )
                for item in db.scalars(stmt)
            ]

    def ensure_identify_relic_profile(
        self,
        *,
        title: str,
    ) -> RelicProfile:
        relic_id = title.strip()
        if not relic_id:
            raise ValueError("Identify title cannot be empty")

        with self._session_factory() as db:
            existing = db.get(RelicProfileRecord, relic_id)
            if existing is not None:
                return self._to_profile(existing)

            unknown_stmt = (
                select(RelicProfileRecord)
                .where(RelicProfileRecord.is_unknown.is_(True))
                .order_by(RelicProfileRecord.relic_id.asc())
                .limit(1)
            )
            unknown = db.scalar(unknown_stmt)

            first_message = ""
            personality = ""
            topics_json = "[]"
            avatar = ""
            if unknown is not None:
                first_message = unknown.first_message
                personality = unknown.personality
                topics_json = unknown.topics_json
                avatar = unknown.avatar or ""

            record = RelicProfileRecord(
                relic_id=relic_id,
                name=relic_id,
                avatar=avatar,
                first_message=first_message,
                personality=personality,
                topics_json=topics_json,
                keywords_json=json.dumps([relic_id], ensure_ascii=False),
                is_unknown=False,
                life_snapshot_url="https://cdn.iher.ai/charaboard/012b4b95-b85d-4bee-90c7-37c752705f28.png",
                created_at=_utcnow(),
                updated_at=_utcnow(),
            )
            db.add(record)
            db.commit()
            return self._to_profile(record)

    def pick_relic_by_detect_result(self, *, detect_result: str, image_url: str) -> RelicProfile:
        text = f"{detect_result}\n{image_url}".lower()
        profiles = self.list_relic_profiles()

        best_profile: RelicProfile | None = None
        best_score = 0
        for profile in profiles:
            score = 0
            if profile.name and profile.name.lower() in text:
                score += 8
            if profile.relic_id.lower() in text:
                score += 5
            for keyword in profile.keywords:
                if keyword.lower() in text:
                    score += 2

            if score > best_score:
                best_score = score
                best_profile = profile

        if best_profile is not None and best_score > 0:
            return best_profile

        unknown = self.get_unknown_relic_profile()
        if unknown is None:
            raise LookupError("Unknown relic profile is not configured")
        return unknown

    def update_life_snapshot_url(self, relic_id: str, url: str) -> None:
        """更新文物的生活随拍图片URL

        Args:
            relic_id: 文物ID
            url: 图片URL
        """
        with self._session_factory() as db:
            relic = db.get(RelicProfileRecord, relic_id)
            if relic is None:
                raise ValueError(f"Relic not found: {relic_id}")

            relic.life_snapshot_url = url
            relic.updated_at = _utcnow()
            db.commit()

    def seed_from_file_if_empty(self, seed_path: str | Path) -> None:
        with self._session_factory() as db:
            relic_exists = db.scalar(select(RelicProfileRecord.relic_id).limit(1))
            tool_exists = db.scalar(select(ToolDefinitionRecord.tool_id).limit(1))
            if relic_exists is not None and tool_exists is not None:
                return

        path = Path(seed_path)
        if not path.exists():
            raise FileNotFoundError(f"Catalog seed file not found: {path}")

        raw = json.loads(path.read_text(encoding="utf-8"))
        relic_items = raw.get("relics", [])
        tool_items = raw.get("tools", [])
        if not isinstance(relic_items, list) or not isinstance(tool_items, list):
            raise ValueError("Catalog seed file format invalid: relics/tools must be arrays")

        with self._session_factory() as db:
            if db.scalar(select(RelicProfileRecord.relic_id).limit(1)) is None:
                for item in relic_items:
                    payload = self._normalize_relic_seed(item)
                    db.add(
                        RelicProfileRecord(
                            relic_id=payload["relic_id"],
                            name=payload["name"],
                            avatar=payload["avatar"],
                            first_message=payload["first_message"],
                            personality=payload["personality"],
                            topics_json=json.dumps(payload["topics"], ensure_ascii=False),
                            keywords_json=json.dumps(payload["keywords"], ensure_ascii=False),
                            is_unknown=payload["is_unknown"],
                            created_at=_utcnow(),
                            updated_at=_utcnow(),
                        )
                    )

            if db.scalar(select(ToolDefinitionRecord.tool_id).limit(1)) is None:
                for item in tool_items:
                    payload = self._normalize_tool_seed(item)
                    db.add(
                        ToolDefinitionRecord(
                            tool_id=payload["tool_id"],
                            name=payload["name"],
                            command=payload["command"],
                            description=payload["description"],
                            example=payload["example"],
                            created_at=_utcnow(),
                            updated_at=_utcnow(),
                        )
                    )

            db.commit()

    @staticmethod
    def _to_profile(item: RelicProfileRecord) -> RelicProfile:
        topics = _parse_json_list(item.topics_json)
        keywords = _parse_json_list(item.keywords_json)
        return RelicProfile(
            relic_id=item.relic_id,
            name=item.name,
            avatar=item.avatar or "",
            first_message=item.first_message,
            personality=item.personality,
            topics=tuple(topics),
            keywords=tuple(keywords),
            life_snapshot_url=item.life_snapshot_url,
        )

    @staticmethod
    def _normalize_relic_seed(item: Any) -> dict[str, Any]:
        if not isinstance(item, dict):
            raise ValueError("Catalog seed relic item must be object")
        relic_id = str(item.get("relic_id", "")).strip()
        name = str(item.get("name", "")).strip()
        if not relic_id or not name:
            raise ValueError("Catalog seed relic item missing relic_id or name")

        topics = item.get("topics", [])
        keywords = item.get("keywords", [])
        if not isinstance(topics, list) or not isinstance(keywords, list):
            raise ValueError(f"Catalog seed relic topics/keywords invalid: {relic_id}")

        return {
            "relic_id": relic_id,
            "name": name,
            "avatar": str(item.get("avatar", "")).strip(),
            "first_message": str(item.get("first_message", "")).strip(),
            "personality": str(item.get("personality", "")).strip(),
            "topics": [str(topic) for topic in topics if str(topic).strip()],
            "keywords": [str(keyword) for keyword in keywords if str(keyword).strip()],
            "is_unknown": bool(item.get("is_unknown", False)),
        }

    @staticmethod
    def _normalize_tool_seed(item: Any) -> dict[str, str]:
        if not isinstance(item, dict):
            raise ValueError("Catalog seed tool item must be object")
        tool_id = str(item.get("tool_id", "")).strip()
        name = str(item.get("name", "")).strip()
        if not tool_id or not name:
            raise ValueError("Catalog seed tool item missing tool_id or name")

        return {
            "tool_id": tool_id,
            "name": name,
            "command": str(item.get("command", "")).strip(),
            "description": str(item.get("description", "")).strip(),
            "example": str(item.get("example", "")).strip(),
        }


def _parse_json_list(value: str) -> list[str]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if str(item).strip()]
