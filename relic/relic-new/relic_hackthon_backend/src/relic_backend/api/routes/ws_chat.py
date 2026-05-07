from __future__ import annotations

from fastapi import APIRouter, Query, Request, WebSocket, WebSocketDisconnect

from relic_backend.gateway.ws_connection_manager import WSConnectionManager
from relic_backend.services.chat_service import ChatService

router = APIRouter(prefix="/ws", tags=["ws"])


def get_chat_service(request: Request) -> ChatService:
    return request.app.state.chat_service


def get_ws_manager(request: Request) -> WSConnectionManager:
    return request.app.state.ws_manager


@router.websocket("/chat/{session_id}")
async def ws_chat(
    websocket: WebSocket,
    session_id: str,
    device_id: str | None = Query(default=None),
) -> None:
    app = websocket.app
    chat_service: ChatService = app.state.chat_service
    ws_manager: WSConnectionManager = app.state.ws_manager

    if not device_id:
        await websocket.close(code=4401)
        return

    await ws_manager.connect(session_id=session_id, websocket=websocket)

    try:
        while True:
            payload = await websocket.receive_json()
            if not isinstance(payload, dict):
                await ws_manager.send_event(
                    websocket,
                    {
                        "type": "error",
                        "data": {
                            "code": "invalid_payload",
                            "message": "消息体必须是 JSON 对象",
                        },
                    },
                )
                continue

            async for event in chat_service.handle_ws_event(session_id=session_id, event=payload):
                await ws_manager.send_event(websocket, event)
    except WebSocketDisconnect:
        ws_manager.disconnect(session_id=session_id, websocket=websocket)
