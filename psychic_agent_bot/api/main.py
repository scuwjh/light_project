"""FastAPI 主入口"""
import logging
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.middleware.request_id import RequestIdMiddleware
from api.routes import advisor, health, router
from api_config.settings import config
from utils.logging_config import setup_json_logging


def create_app() -> FastAPI:
    """创建 FastAPI 应用"""

    # 加载环境变量
    from main import load_env
    load_env()

    # 初始化日志
    setup_json_logging(level=getattr(logging, config.main.log_level))

    # 创建应用
    app = FastAPI(
        title=config.api.title,
        version=config.api.version,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS 中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Request ID 中间件
    app.add_middleware(RequestIdMiddleware)

    # 全局异常处理
    @app.exception_handler(Exception)
    async def global_exception_handler(request, exc: Exception):
        from api.middleware.request_id import get_request_id

        log_id = get_request_id() or "unknown"
        logging.exception(f"Global exception for log_id: {log_id}")

        return JSONResponse(
            status_code=500,
            content={"message": "Internal server error", "log_id": log_id, "error": str(exc)},
        )

    # 注册路由
    app.include_router(advisor.router, prefix="/api/v1", tags=["Advisor"])
    app.include_router(router.router, prefix="/api/v1", tags=["Router"])
    app.include_router(health.router, tags=["Health"])

    logging.info("FastAPI application initialized")
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    # 加载环境变量
    from main import load_env, validate_env

    load_env()
    validate_env()

    port = int(sys.argv[1]) if len(sys.argv) > 1 else config.api.port
    uvicorn.run(
        app,
        host=config.api.host,
        port=port,
        log_level=config.main.log_level.lower(),
    )
