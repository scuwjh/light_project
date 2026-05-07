import logging
import os
from contextlib import asynccontextmanager
from threading import RLock
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from mem0 import Memory

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

# Load environment variables
load_dotenv()

MEM0_MAIN_LLM_CONFIG = {
    "temperature": 1.0,
    "max_tokens": 8192,
    "top_p": 0.95,
    "presence_penalty": 1.5,
}


def parse_optional_bool_env(name: str) -> bool | None:
    raw_value = os.environ.get(name)
    if raw_value is None:
        return None
    lowered = raw_value.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} 必须是布尔值字符串，而不是 {raw_value!r}")


POSTGRES_HOST = os.environ.get("POSTGRES_HOST", "postgres")
POSTGRES_PORT = os.environ.get("POSTGRES_PORT", "5432")
POSTGRES_DB = os.environ.get("POSTGRES_DB", "postgres")
POSTGRES_USER = os.environ.get("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "postgres")
POSTGRES_COLLECTION_NAME = os.environ.get("POSTGRES_COLLECTION_NAME", "memories")

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_API_BASE = os.environ.get("OPENAI_BASE_URL") or os.environ.get("OPENAI_API_BASE", "https://api.openai.com/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
LLM_ENABLE_THINKING = parse_optional_bool_env("MEM0_LLM_ENABLE_THINKING")
EMBEDDING_API_KEY = (
    os.environ.get("EMBEDDING_API_KEY")
    or os.environ.get("DASHSCOPE_API_KEY")
    or OPENAI_API_KEY
)
EMBEDDING_API_BASE = (
    os.environ.get("EMBEDDING_API_BASE")
    or os.environ.get("DASHSCOPE_EMBEDDING_BASE_URL")
    or "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
)
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", os.environ.get("DASHSCOPE_EMBEDDING_MODEL", "text-embedding-v4"))
EMBEDDING_DIMS = int(os.environ.get("EMBEDDING_DIMS", os.environ.get("DASHSCOPE_EMBEDDING_DIMS", "1024")))

MEM0_RERANKER_PROVIDER = os.environ.get("MEM0_RERANKER_PROVIDER", "llm_reranker")
MEM0_RERANKER_MODEL = os.environ.get("MEM0_RERANKER_MODEL", "gpt-4o-mini")
MEM0_RERANKER_API_KEY = os.environ.get("MEM0_RERANKER_API_KEY") or OPENAI_API_KEY
MEM0_RERANKER_TOP_K = int(os.environ.get("MEM0_RERANKER_TOP_K", "10"))
MEM0_RERANKER_ENABLED = os.environ.get("MEM0_RERANKER_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
MEM0_THREAD_POOL_WORKERS = int(os.environ.get("MEM0_THREAD_POOL_WORKERS", "0")) or None
HISTORY_DB_PATH = os.environ.get("HISTORY_DB_PATH", "/app/history/history.db")

# mem0 的 llm_reranker 依赖 OPENAI_BASE_URL 环境变量读取网关地址
os.environ.setdefault("OPENAI_BASE_URL", OPENAI_API_BASE)

DEFAULT_CONFIG = {
    "version": "v1.1",
    "vector_store": {
        "provider": "pgvector",
        "config": {
            "host": POSTGRES_HOST,
            "port": int(POSTGRES_PORT),
            "dbname": POSTGRES_DB,
            "user": POSTGRES_USER,
            "password": POSTGRES_PASSWORD,
            "collection_name": POSTGRES_COLLECTION_NAME,
            "embedding_model_dims": EMBEDDING_DIMS,
        },
    },
    "llm": {
        "provider": "openai",
        "config": {
            "api_key": OPENAI_API_KEY,
            "model": LLM_MODEL,
            "openai_base_url": OPENAI_API_BASE,
            **MEM0_MAIN_LLM_CONFIG,
        }
    },
    "embedder": {
        "provider": "dashscope",
        "config": {
            "api_key": EMBEDDING_API_KEY,
            "model": EMBEDDING_MODEL,
            "base_url": EMBEDDING_API_BASE,
            "embedding_dims": EMBEDDING_DIMS,
            "request_timeout": int(os.environ.get("MEM0_EMBEDDING_TIMEOUT_SEC", "30")),
        }
    },
    "history_db_path": HISTORY_DB_PATH,
}

if LLM_ENABLE_THINKING is not None:
    DEFAULT_CONFIG["llm"]["config"]["enable_thinking"] = LLM_ENABLE_THINKING

if MEM0_RERANKER_ENABLED:
    DEFAULT_CONFIG["reranker"] = {
        "provider": MEM0_RERANKER_PROVIDER,
        "config": {
            "provider": "openai",
            "model": MEM0_RERANKER_MODEL,
            "api_key": MEM0_RERANKER_API_KEY,
            "top_k": MEM0_RERANKER_TOP_K,
            "temperature": 0.0,
            "max_tokens": 60,
        },
    }

if MEM0_THREAD_POOL_WORKERS:
    DEFAULT_CONFIG["thread_pool_workers"] = MEM0_THREAD_POOL_WORKERS


MEMORY_INSTANCE: Memory | None = None
MEMORY_LOCK = RLock()


def _is_executor_shutdown(memory_instance: Memory | None) -> bool:
    if memory_instance is None:
        return False
    executor = getattr(memory_instance, "executor", None)
    return bool(getattr(executor, "_shutdown", False))


def close_memory_instance() -> None:
    global MEMORY_INSTANCE
    with MEMORY_LOCK:
        if MEMORY_INSTANCE is None:
            return
        close_method = getattr(MEMORY_INSTANCE, "close", None)
        if callable(close_method):
            close_method()
        MEMORY_INSTANCE = None


def get_memory_instance() -> Memory:
    global MEMORY_INSTANCE
    with MEMORY_LOCK:
        if _is_executor_shutdown(MEMORY_INSTANCE):
            logging.warning("Detected shutdown mem0 executor, rebuilding memory instance.")
            close_memory_instance()
        if MEMORY_INSTANCE is None:
            MEMORY_INSTANCE = Memory.from_config(DEFAULT_CONFIG)
        return MEMORY_INSTANCE


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        yield
    finally:
        close_memory_instance()

app = FastAPI(
    title="Mem0 REST APIs",
    description="A REST API for managing and searching memories for your AI Agents and Apps.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", summary="Health check")
def health():
    return {"status": "ok"}


class Message(BaseModel):
    role: str = Field(..., description="Role of the message (user or assistant).")
    content: str = Field(..., description="Message content.")


class MemoryCreate(BaseModel):
    messages: List[Message] = Field(..., description="List of messages to store.")
    user_id: Optional[str] = None
    agent_id: Optional[str] = None
    run_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class SearchRequest(BaseModel):
    query: str = Field(..., description="Search query.")
    user_id: Optional[str] = None
    run_id: Optional[str] = None
    agent_id: Optional[str] = None
    filters: Optional[Dict[str, Any]] = None


@app.post("/configure", summary="Configure Mem0")
def set_config(config: Dict[str, Any]):
    """Set memory configuration."""
    global MEMORY_INSTANCE
    with MEMORY_LOCK:
        close_memory_instance()
        MEMORY_INSTANCE = Memory.from_config(config)
    return {"message": "Configuration set successfully"}


@app.post("/memories", summary="Create memories")
def add_memory(memory_create: MemoryCreate):
    """Store new memories."""
    if not any([memory_create.user_id, memory_create.agent_id, memory_create.run_id]):
        raise HTTPException(status_code=400, detail="At least one identifier (user_id, agent_id, run_id) is required.")

    params = {k: v for k, v in memory_create.model_dump().items() if v is not None and k != "messages"}
    try:
        response = get_memory_instance().add(messages=[m.model_dump() for m in memory_create.messages], **params)
        return JSONResponse(content=response)
    except Exception as e:
        logging.exception("Error in add_memory:")  # This will log the full traceback
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/memories", summary="Get memories")
def get_all_memories(
    user_id: Optional[str] = None,
    run_id: Optional[str] = None,
    agent_id: Optional[str] = None,
):
    """Retrieve stored memories."""
    if not any([user_id, run_id, agent_id]):
        raise HTTPException(status_code=400, detail="At least one identifier is required.")
    try:
        params = {
            k: v for k, v in {"user_id": user_id, "run_id": run_id, "agent_id": agent_id}.items() if v is not None
        }
        return get_memory_instance().get_all(**params)
    except Exception as e:
        logging.exception("Error in get_all_memories:")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/memories/{memory_id}", summary="Get a memory")
def get_memory(memory_id: str):
    """Retrieve a specific memory by ID."""
    try:
        return get_memory_instance().get(memory_id)
    except Exception as e:
        logging.exception("Error in get_memory:")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/search", summary="Search memories")
def search_memories(search_req: SearchRequest):
    """Search for memories based on a query."""
    try:
        params = {k: v for k, v in search_req.model_dump().items() if v is not None and k != "query"}
        return get_memory_instance().search(query=search_req.query, **params)
    except Exception as e:
        logging.exception("Error in search_memories:")
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/memories/{memory_id}", summary="Update a memory")
def update_memory(memory_id: str, updated_memory: Dict[str, Any]):
    """Update an existing memory with new content.

    Args:
        memory_id (str): ID of the memory to update
        updated_memory (str): New content to update the memory with

    Returns:
        dict: Success message indicating the memory was updated
    """
    try:
        return get_memory_instance().update(memory_id=memory_id, data=updated_memory)
    except Exception as e:
        logging.exception("Error in update_memory:")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/memories/{memory_id}/history", summary="Get memory history")
def memory_history(memory_id: str):
    """Retrieve memory history."""
    try:
        return get_memory_instance().history(memory_id=memory_id)
    except Exception as e:
        logging.exception("Error in memory_history:")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/memories/{memory_id}", summary="Delete a memory")
def delete_memory(memory_id: str):
    """Delete a specific memory by ID."""
    try:
        get_memory_instance().delete(memory_id=memory_id)
        return {"message": "Memory deleted successfully"}
    except Exception as e:
        logging.exception("Error in delete_memory:")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/memories", summary="Delete all memories")
def delete_all_memories(
    user_id: Optional[str] = None,
    run_id: Optional[str] = None,
    agent_id: Optional[str] = None,
):
    """Delete all memories for a given identifier."""
    if not any([user_id, run_id, agent_id]):
        raise HTTPException(status_code=400, detail="At least one identifier is required.")
    try:
        params = {
            k: v for k, v in {"user_id": user_id, "run_id": run_id, "agent_id": agent_id}.items() if v is not None
        }
        get_memory_instance().delete_all(**params)
        return {"message": "All relevant memories deleted"}
    except Exception as e:
        logging.exception("Error in delete_all_memories:")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/reset", summary="Reset all memories")
def reset_memory():
    """Completely reset stored memories."""
    try:
        get_memory_instance().reset()
        return {"message": "All memories reset"}
    except Exception as e:
        logging.exception("Error in reset_memory:")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/", summary="Redirect to the OpenAPI documentation", include_in_schema=False)
def home():
    """Redirect to the OpenAPI documentation."""
    return RedirectResponse(url="/docs")
