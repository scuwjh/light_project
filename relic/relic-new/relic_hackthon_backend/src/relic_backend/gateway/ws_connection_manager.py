from __future__ import annotations

import logging
from collections import defaultdict

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WSConnectionManager:
    def __init__(self):
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[session_id].add(websocket)

    def disconnect(self, session_id: str, websocket: WebSocket) -> None:
        self._connections[session_id].discard(websocket)
        if not self._connections[session_id]:
            self._connections.pop(session_id, None)

    async def send_event(self, websocket: WebSocket, event: dict[str, object]) -> None:
        event_type = event.get("type", "unknown")
        event_data = event.get("data", {})
        logger.info("ws send event: type=%s data=%s", event_type, event_data)
        await websocket.send_json(event)

    async def broadcast(self, session_id: str, event: dict[str, object]) -> None:
        event_type = event.get("type", "unknown")
        event_data = event.get("data", {})
        logger.info("ws broadcast event: session_id=%s type=%s data=%s", session_id, event_type, event_data)
        for websocket in list(self._connections.get(session_id, set())):
            await websocket.send_json(event)
