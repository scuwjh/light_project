import os
import logging
from time import perf_counter
from pathlib import Path

from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

from fastapi import FastAPI, Request, Response

from relic_backend.api.routes.health import router as health_router
from relic_backend.api.routes.sessions import router as sessions_router
from relic_backend.api.routes.ws_chat import router as ws_router
from relic_backend.agents.relic_registry import RelicRegistry
from relic_backend.config import load_settings
from relic_backend.db.repositories.catalog_repository import CatalogRepository
from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.db.session import create_session_factory, create_sqlite_engine
from relic_backend.gateway.ws_connection_manager import WSConnectionManager
from relic_backend.llm.client import CharaboardV1LLMClient
from relic_backend.llm.logger import LLMCallLogger
from relic_backend.orchestrator.dispatcher import Dispatcher
from relic_backend.orchestrator.next_speaker_predictor import NextSpeakerPredictor
from relic_backend.services.chat_service import ChatService
from relic_backend.services.image_generation_service import ImageGenerationService
from relic_backend.services.session_service import SessionService
from relic_backend.tools.tool_executor import ToolExecutor

logger = logging.getLogger(__name__)
_LOGGING_CONFIGURED = False


def _configure_logging() -> None:
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return

    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    root_logger = logging.getLogger()

    if not root_logger.handlers:
        # 创建日志目录
        log_dir = Path("./logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "app.log"

        # 日志格式
        formatter = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")

        # 控制台 handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)

        # 文件 handler (按天轮转)
        from logging.handlers import TimedRotatingFileHandler
        file_handler = TimedRotatingFileHandler(
            filename=str(log_file),
            when="midnight",
            interval=1,
            backupCount=30,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)

        # 添加 handlers
        root_logger.setLevel(level)
        root_logger.addHandler(console_handler)
        root_logger.addHandler(file_handler)
    else:
        root_logger.setLevel(level)

    _LOGGING_CONFIGURED = True


def _request_body_preview(body: bytes, max_chars: int) -> str:
    if not body:
        return ""
    text = body.decode("utf-8", errors="replace")
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}...(truncated,total_chars={len(text)})"


def _read_request_log_max_chars() -> int:
    raw_value = os.getenv("REQUEST_LOG_BODY_MAX_CHARS", "4096")
    try:
        return max(int(raw_value), 0)
    except ValueError:
        return 4096


def create_app(
    database_url: str | None = None,
    llm_client_override: CharaboardV1LLMClient | None = None,
) -> FastAPI:
    _configure_logging()
    resolved_database_url = database_url or os.getenv(
        "DATABASE_URL",
        "sqlite+pysqlite:///./relic_backend.db",
    )
    logger.info("create_app start: database_url=%s", resolved_database_url)
    settings = load_settings()
    engine = create_sqlite_engine(resolved_database_url)
    session_factory = create_session_factory(engine)
    session_repo = SessionRepository(session_factory=session_factory)
    catalog_repo = CatalogRepository(session_factory=session_factory)

    # 创建 LLM 调用日志记录器
    llm_log_dir = Path("./logs/llm_calls")
    llm_log_dir.mkdir(parents=True, exist_ok=True)
    llm_call_logger = LLMCallLogger(llm_log_dir / "llm_calls.jsonl")

    llm_client = llm_client_override
    if llm_client is None and settings.charaboard_api_key:
        llm_client = CharaboardV1LLMClient(
            api_key=settings.charaboard_api_key,
            base_url=settings.charaboard_base_url,
            app_id=settings.charaboard_app_id,
            platform_id=settings.charaboard_platform_id,
            quality=settings.charaboard_quality,
            max_time=settings.charaboard_max_time,
            timeout=settings.charaboard_timeout_seconds,
            call_logger=llm_call_logger,
        )

    # 创建图片生成服务
    image_service = None
    if settings.charaboard_image_api_key:
        image_service = ImageGenerationService(
            llm_client=llm_client,
            api_key=settings.charaboard_image_api_key,
            image_base_url=settings.charaboard_image_base_url,
            app_id=settings.charaboard_app_id,
            platform_id=settings.charaboard_platform_id,
            prompt_gpt_type=settings.image_prompt_gpt_type,
            timeout=120.0,
        )

    # ChatService 需要在 SessionService 之前创建，因为 SessionService 需要引用它
    predictor = NextSpeakerPredictor(
        llm_client=llm_client,
        gpt_type=settings.stage_manager_gpt_type,
    )
    dispatcher = Dispatcher(predictor=predictor)
    relic_registry = RelicRegistry(catalog_repo=catalog_repo)
    tool_executor = ToolExecutor()
    chat_service = ChatService(
        session_repo=session_repo,
        dispatcher=dispatcher,
        relic_registry=relic_registry,
        tool_executor=tool_executor,
        llm_client=llm_client,
        single_chat_gpt_type=settings.single_chat_gpt_type,
    )

    session_service = SessionService(
        session_repo=session_repo,
        catalog_repo=catalog_repo,
        llm_client=llm_client,
        identify_gpt_type=settings.identify_gpt_type,
        single_chat_gpt_type=settings.single_chat_gpt_type,
        image_service=image_service,
        chat_service=chat_service,
    )
    ws_manager = WSConnectionManager()

    app = FastAPI(title="Relic Hackthon Backend")

    request_log_max_chars = _read_request_log_max_chars()

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next) -> Response:
        started_at = perf_counter()
        request_body = await request.body()
        body_preview = _request_body_preview(request_body, request_log_max_chars)
        query_string = request.url.query
        client_ip = request.client.host if request.client else ""
        request_id = request.headers.get("X-Request-ID", "")
        user_agent = request.headers.get("User-Agent", "")
        logger.info(
            "http request start: method=%s path=%s query=%s device_id=%s request_id=%s client_ip=%s user_agent=%s body_bytes=%s body_preview=%s",
            request.method,
            request.url.path,
            query_string,
            request.headers.get("Device-ID", ""),
            request_id,
            client_ip,
            user_agent,
            len(request_body),
            body_preview,
        )
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = (perf_counter() - started_at) * 1000
            logger.exception(
                "http request error: method=%s path=%s duration_ms=%.2f",
                request.method,
                request.url.path,
                duration_ms,
            )
            raise

        duration_ms = (perf_counter() - started_at) * 1000
        logger.info(
            "http request end: method=%s path=%s status_code=%s duration_ms=%.2f",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    app.state.session_service = session_service
    app.state.chat_service = chat_service
    app.state.ws_manager = ws_manager
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(sessions_router, prefix="/api/v1")
    app.include_router(ws_router)
    logger.info("create_app completed")
    return app


app = create_app()
