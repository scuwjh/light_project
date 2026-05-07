from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response, status

from relic_backend.domain.schemas.session import (
    AddMemberRequest,
    AddMemberResponse,
    CreateGroupSessionRequest,
    CreateGroupSessionResponse,
    CreateManualGroupSessionRequest,
    IdentifySessionRequest,
    IdentifySessionResponse,
    InvitationRespondRequest,
    InvitationRespondSuccess,
    MentionOptionsResponse,
    MessageResponse,
    RelicDetailResponse,
    RelicListResponse,
    SessionSummary,
)
from relic_backend.services.session_service import SessionService

router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_session_service(request: Request) -> SessionService:
    return request.app.state.session_service


@router.post("/identify", response_model=IdentifySessionResponse)
def identify_session(
    payload: IdentifySessionRequest,
    background_tasks: BackgroundTasks,
    device_id: str = Header(..., alias="Device-ID"),
    service: SessionService = Depends(get_session_service),
) -> IdentifySessionResponse:
    return service.identify_and_create_session(
        device_id=device_id,
        image_base64=payload.image_base64,
        image_url=payload.image_url,
        enable_search=payload.enable_search,
        background_tasks=background_tasks,
    )


@router.post("/group", response_model=CreateGroupSessionResponse)
def create_group_session(
    payload: CreateGroupSessionRequest,
    device_id: str = Header(..., alias="Device-ID"),
    service: SessionService = Depends(get_session_service),
) -> CreateGroupSessionResponse:
    return service.create_group_session(
        device_id=device_id,
        relic_ids=payload.relic_ids,
        topic=payload.topic,
        source_session_id=payload.source_session_id,
    )


@router.post("/manual_group", response_model=CreateGroupSessionResponse)
def create_manual_group_session(
    payload: CreateManualGroupSessionRequest,
    device_id: str = Header(..., alias="Device-ID"),
    service: SessionService = Depends(get_session_service),
) -> CreateGroupSessionResponse:
    return service.create_manual_group_session(
        device_id=device_id,
        relic_ids=payload.relic_ids,
        topic=payload.topic,
        source_session_id=payload.source_session_id,
    )


@router.get("/relics", response_model=RelicListResponse)
def list_relics(
    device_id: str = Header(..., alias="Device-ID"),
    service: SessionService = Depends(get_session_service),
) -> RelicListResponse:
    return service.list_relics(device_id=device_id)


@router.get("", response_model=list[SessionSummary])
def list_sessions(
    device_id: str = Header(..., alias="Device-ID"),
    service: SessionService = Depends(get_session_service),
) -> list[SessionSummary]:
    return service.list_sessions(device_id=device_id)


@router.get("/{session_id}/messages", response_model=list[MessageResponse])
def list_messages(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> list[MessageResponse]:
    return service.list_messages(session_id=session_id)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> Response:
    service.delete_session(session_id=session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{session_id}/members", response_model=AddMemberResponse)
def add_member(
    session_id: str,
    payload: AddMemberRequest,
    service: SessionService = Depends(get_session_service),
) -> AddMemberResponse:
    return service.add_member(session_id=session_id, relic_id=payload.relic_id)


@router.get("/{session_id}/mention_options", response_model=MentionOptionsResponse)
def mention_options(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> MentionOptionsResponse:
    return service.mention_options(session_id=session_id)


@router.get("/relics/{relic_id}", response_model=RelicDetailResponse)
def get_relic_detail(
    relic_id: str,
    device_id: str = Header(..., alias="Device-ID"),
    service: SessionService = Depends(get_session_service),
) -> RelicDetailResponse:
    return service.get_relic_detail(relic_id=relic_id, device_id=device_id)


@router.post(
    "/{session_id}/invitations/{invitation_id}/respond",
    response_model=InvitationRespondSuccess,
)
async def respond_to_invitation(
    session_id: str,
    invitation_id: str,
    payload: InvitationRespondRequest,
    request: Request,
    service: SessionService = Depends(get_session_service),
) -> InvitationRespondSuccess:
    result = service.respond_to_invitation(
        session_id=session_id,
        invitation_id=invitation_id,
        action=payload.action,
    )

    # 如果接受邀请且有新成员加入，通过 WebSocket 广播通知并触发新成员发言
    if result.success and result.action == "accept" and result.new_member:
        ws_manager = request.app.state.ws_manager
        await ws_manager.broadcast(
            session_id=session_id,
            event={
                "type": "member_joined",
                "data": {
                    "member": result.new_member,
                },
            },
        )

        # 触发新成员主动发言
        chat_service = request.app.state.chat_service
        async for event in chat_service.handle_member_added(
            session_id=session_id,
            new_member_id=result.new_member["id"],
        ):
            await ws_manager.broadcast(session_id=session_id, event=event)

    return result
