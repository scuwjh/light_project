# Light Memory Mem0 Service Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 在 `light_memory` 中落一个正式的 mem0 对外服务，去掉 `/configure`，固定配置启动，提供 `health / memory/write / memory/retrieve` 三个接口。

**Architecture:** 服务入口放在根目录 `server.py`，配置通过 `CONF_FILE` 指向独立 TOML 文件，startup 时先校验 qdrant collection 的向量维度和距离类型，再初始化本地 mem0 `AsyncMemory` 实例。HTTP 层只做 schema 校验和错误返回，mem0 参数映射、结果转换、`formatted_prompt` 拼接都集中在一个很薄的 `mem0_runtime.py`。

**Tech Stack:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, tomllib, 本地 path 依赖 mem0 (`/data/shi/repos/mem0`), Qdrant, SQLite history

---

### Task 1: 补齐项目依赖和业务 Schema

**Files:**
- Modify: `/data/shi/online/release/light_memory/pyproject.toml`
- Modify: `/data/shi/online/release/light_memory/schema.py`

**Step 1: 调整 `pyproject.toml` 到正式服务依赖**

加入最小依赖，不提前加多余库：

```toml
[tool.poetry.dependencies]
python = "^3.12"
pydantic = "^2.12.5"
fastapi = "^0.115.2"
uvicorn = "^0.32.0"
mem0ai = { path = "/data/shi/repos/mem0", develop = true }
```

不要额外加 `sqlalchemy`、`alembic`、`pydantic-settings` 之类库。

**Step 2: 扩充 `schema.py` 的请求字段**

在现有请求里补可选字段，为后续 `formatted_prompt` 和 mem0 metadata 留位置：

```python
class BaseMemoryRequest(BaseModel):
    log_id: Optional[str] = None
    user_id: str
    assistant_id: str
    product: str
    group_id: Optional[str] = None
    user_name: Optional[str] = None
    bot_name: Optional[str] = None
    msgs: List[MessageIn] = []
```

第一版先不把 `user_name` / `bot_name` 注入 mem0 抽取 prompt，只写入 metadata 并给 `formatted_prompt` 使用。

**Step 3: 统一响应字段的默认语义**

保留现有 `MemoryWriteResponse` / `MemoryRetrieveResponse`，但实现时统一遵守：

- `status`: 只先返回 `ok` / `failed`
- `new_memories`: 来自 mem0 `add()` 的 `results`
- `formatted_prompt`: runtime 内拼接，不透传 mem0 原始结构

**Step 4: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light_memory
poetry run python -m py_compile schema.py
```

Expected: 命令无输出，退出码为 0。

**Step 5: Commit**

```bash
git -C /data/shi/online/release/light_memory add pyproject.toml schema.py
git -C /data/shi/online/release/light_memory commit -m "feat: prepare light memory service schema"
```

### Task 2: 接入 `CONF_FILE` 配置加载

**Files:**
- Create: `/data/shi/online/release/light_memory/config.py`
- Create: `/data/shi/online/release/light_memory/configs/light_memory.dev.toml`
- Create: `/data/shi/online/release/light_memory/configs/light_memory.prod.toml`
- Create: `/data/shi/online/release/light_memory/configs/light_memory.dev.real.toml`
- Create: `/data/shi/online/release/light_memory/prompt/fact_prompt.txt`
- Create: `/data/shi/online/release/light_memory/prompt/update_prompt.txt`

**Step 1: 写 `config.py`**

实现方式对齐 `user-profile-v2` 的 `CONF_FILE` 思路，但用 Python 3.12 自带 `tomllib`：

```python
import os
import tomllib
from pathlib import Path
from types import SimpleNamespace

DEFAULT_CONF = Path(__file__).resolve().parent / "configs" / "light_memory.dev.toml"
CONF_FILE = Path(os.environ.get("CONF_FILE") or DEFAULT_CONF)

with CONF_FILE.open("rb") as f:
    raw_conf = tomllib.load(f)

def ns(obj):
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: ns(v) for k, v in obj.items()})
    return obj

conf = ns(raw_conf)
```

需要显式校验以下字段存在：

- `server.host`
- `server.port`
- `server.log_level`
- `runtime.runtime_key`
- `prompts.fact_prompt_file`
- `prompts.update_prompt_file`
- `mem0.vector_store.config.collection_name`
- `mem0.vector_store.config.embedding_model_dims`
- `mem0.history_db_path`

**Step 2: 写配置样例**

开发样例配置至少包括：

```toml
[server]
host = "0.0.0.0"
port = 8091
log_level = "INFO"
log_dir = "./logs"

[runtime]
runtime_key = "light-memory-dev-mem0"

[prompts]
fact_prompt_file = "./prompt/fact_prompt.txt"
update_prompt_file = "./prompt/update_prompt.txt"

[mem0]
history_db_path = "./data/history.dev.db"
top_k_default = 10

[mem0.vector_store]
provider = "qdrant"

[mem0.vector_store.config]
host = "127.0.0.1"
port = 6333
collection_name = "light_memory_dev"
embedding_model_dims = 4096

[mem0.llm]
provider = "openai"

[mem0.llm.config]
api_key = "..."
model = "gpt-oss-120b-fast"
openai_base_url = "http://192.168.12.226:7000/v1"
temperature = 1.0
max_tokens = 8192
top_p = 0.95

[mem0.embedder]
provider = "openai"

[mem0.embedder.config]
api_key = "..."
model = "qwen/qwen3-embedding-8b"
openai_base_url = "https://api.novita.ai/openai"
embedding_dims = 4096
```

这里的样例配置只放占位符，不写真实 key。  
运行时实际使用 `configs/light_memory.dev.real.toml`，把这两个真实 key 写进去：

- `mem0.llm.config.api_key` 使用 `LOCAL_NEW_API_KEY`
- `mem0.embedder.config.api_key` 使用 `NOVITA_API_KEY`

这里的 `embedding_dims = 4096` 对齐 `qwen/qwen3-embedding-8b` 当前公开资料中的 4096 维输出能力；如果后续你在 Novita 侧显式改了输出维度，这里和 qdrant collection 校验也要一起同步改。

**Step 3: 放入默认 prompt 文件**

不要临时重写 prompt 内容。  
第一版直接把当前 `test_ai_memory_framework` 里这两个最新版本迁到新项目：

- `prompt/fact_prompt.txt` 复制自 `/data/shi/repos/test_ai_memory_framework/prompts/fact_lab/v3.1.txt`
- `prompt/update_prompt.txt` 复制自 `/data/shi/repos/test_ai_memory_framework/prompts/update_lab/update_v3.2.txt`

迁完之后，只做文件位置迁移，不改语义、不改模板变量。

**Step 4: 写私有 real 配置**

新增 `configs/light_memory.dev.real.toml`，结构和样例配置一致，但填入真实的：

- `LOCAL_NEW_API_KEY`
- `NOVITA_API_KEY`

这个 real 配置文件只用于本机运行，不加入版本控制。

**Step 5: 运行配置加载验证**

Run:

```bash
cd /data/shi/online/release/light_memory
CONF_FILE=configs/light_memory.dev.real.toml poetry run python -c "from config import conf; print(conf.runtime.runtime_key, conf.server.port)"
```

Expected: 打印 runtime_key 和端口，不抛异常。

**Step 6: Commit**

```bash
git -C /data/shi/online/release/light_memory add config.py configs/light_memory.dev.toml configs/light_memory.prod.toml prompt/fact_prompt.txt prompt/update_prompt.txt
git -C /data/shi/online/release/light_memory commit -m "feat: add light memory config loader"
```

### Task 3: 固定 Qdrant 启动入口

**Files:**
- Create: `/data/shi/online/release/light_memory/docker-compose.qdrant.yml`
- Create: `/data/shi/online/release/light_memory/data/qdrant/.gitkeep`

**Step 1: 写 qdrant compose**

只提供一个最小可运行的 qdrant 服务，不用临时 `docker run`：

```yaml
services:
  qdrant:
    image: qdrant/qdrant:latest
    container_name: light-memory-qdrant
    ports:
      - "6333:6333"
      - "6334:6334"
    volumes:
      - ./data/qdrant:/qdrant/storage
    restart: unless-stopped
```

**Step 2: 用 compose 启动本机 qdrant**

Run:

```bash
cd /data/shi/online/release/light_memory
docker compose -f docker-compose.qdrant.yml up -d
```

Expected: 本机 qdrant 在 `127.0.0.1:6333` 可用。

**Step 3: Commit**

```bash
git -C /data/shi/online/release/light_memory add docker-compose.qdrant.yml data/qdrant/.gitkeep
git -C /data/shi/online/release/light_memory commit -m "chore: add local qdrant compose"
```

### Task 4: 实现 mem0 runtime 和 startup 结构校验

**Files:**
- Create: `/data/shi/online/release/light_memory/mem0_runtime.py`
- Check: `/data/shi/repos/mem0/mem0/memory/main.py`
- Check: `/data/shi/repos/mem0/mem0/vector_stores/qdrant.py`
- Check: `/data/shi/repos/mem0/mem0/memory/storage.py`

**Step 1: 定义 runtime 对象**

只保留一层薄对象：

```python
class Mem0Runtime:
    def __init__(self, conf):
        self.conf = conf
        self.memory = None
        self.history_lock_fd = None

    async def startup(self):
        self._ensure_qdrant_collection_compatible()
        self._acquire_history_lock()
        self.memory = await AsyncMemory.from_config(self._build_mem0_config())

    async def shutdown(self):
        if self.memory:
            if hasattr(self.memory, "db") and self.memory.db:
                self.memory.db.close()
            vector_client = getattr(getattr(self.memory, "vector_store", None), "client", None)
            if vector_client and hasattr(vector_client, "close"):
                await asyncio.to_thread(vector_client.close)
        self._release_history_lock()
```

不要在这里再做 base class / backend factory。

**Step 2: 校验 qdrant collection 结构**

在初始化 mem0 之前，先用 `QdrantClient` 主动检查 collection：

```python
client = QdrantClient(host=host, port=port)
collections = client.get_collections()

if collection_name not in {item.name for item in collections.collections}:
    return

info = client.get_collection(collection_name=collection_name)
size = info.config.params.vectors.size
distance = info.config.params.vectors.distance.value.lower()

if size != embedding_dims:
    raise RuntimeError(f"Qdrant collection {collection_name} dim mismatch: {size} != {embedding_dims}")

if distance != "cosine":
    raise RuntimeError(f"Qdrant collection {collection_name} distance mismatch: {distance} != cosine")
```

如果 collection 不存在，不要在 startup 里手动创建，交给后续 `AsyncMemory.from_config(...)` 按 mem0 正式路径创建。

**Step 3: 把 prompt 文件内容接到 mem0 配置**

在 `_build_mem0_config()` 里显式读取 txt 文件，并映射到 mem0 原生支持的字段：

```python
fact_prompt = Path(self.conf.prompts.fact_prompt_file).read_text(encoding="utf-8").strip()
update_prompt = Path(self.conf.prompts.update_prompt_file).read_text(encoding="utf-8").strip()

return {
    "version": "v1.1",
    "vector_store": {...},
    "llm": {...},
    "embedder": {...},
    "history_db_path": self.conf.mem0.history_db_path,
    "custom_fact_extraction_prompt": fact_prompt,
    "custom_update_memory_prompt": update_prompt,
}
```

这里不要自己再发明 prompt 字段名，直接对齐 mem0 现有的 `custom_fact_extraction_prompt` / `custom_update_memory_prompt`。

**Step 4: 对 SQLite history 做文件锁**

为了避免两个服务进程写同一个 `history_db_path`，在 runtime 里创建锁文件：

```python
lock_path = f"{history_db_path}.lock"
fd = open(lock_path, "w")
fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
```

拿不到锁就直接启动失败。  
不要试图让两个服务共享一个 history sqlite。

**Step 5: 运行 startup 校验验证**

Run:

```bash
cd /data/shi/online/release/light_memory
CONF_FILE=configs/light_memory.dev.real.toml poetry run python -c "import asyncio; from config import conf; from mem0_runtime import Mem0Runtime; asyncio.run(Mem0Runtime(conf).startup())"
```

Expected: 成功初始化；如果 collection 已存在但维度或距离类型不匹配，应抛明确错误。

**Step 6: Commit**

```bash
git -C /data/shi/online/release/light_memory add mem0_runtime.py
git -C /data/shi/online/release/light_memory commit -m "feat: add mem0 runtime startup guards"
```

### Task 5: 实现写入 / 检索映射和 `formatted_prompt`

**Files:**
- Modify: `/data/shi/online/release/light_memory/mem0_runtime.py`
- Modify: `/data/shi/online/release/light_memory/schema.py`

**Step 1: 实现写入请求映射**

把业务请求转成 mem0 `add()` 需要的参数：

```python
messages = [{"role": m.role, "content": m.text} for m in req.msgs]
metadata = {
    "product": req.product,
    "group_id": req.group_id,
    "log_id": log_id,
    "user_name": req.user_name,
    "bot_name": req.bot_name,
    "source": "light_memory",
}

result = await self.memory.add(
    messages,
    user_id=req.user_id,
    agent_id=req.assistant_id,
    run_id=req.group_id,
    metadata={k: v for k, v in metadata.items() if v is not None},
)
```

**Step 2: 把 mem0 返回转成 `MemoryWriteResponse`**

对 `result["results"]` 做映射：

```python
MemoryItem(
    memory_id=item.get("id"),
    content=item.get("memory", ""),
    role=item.get("role") or "user",
    sender_id=item.get("actor_id"),
    memory_type=item.get("metadata", {}).get("memory_type", ""),
)
```

第一版只把 `ADD` / `UPDATE` / `DELETE` 统一收口到 `new_memories`，不额外区分多种状态码。

**Step 3: 实现检索请求映射**

检索逻辑：

- `query` 非空时直接用 `query`
- `query` 为空时，用 `msgs` 最后一条非空文本回退
- `retrieve_range = "session"`: `user_id + assistant_id + group_id`
- `retrieve_range = "user"`: 只强约束 `user_id`，`assistant_id/group_id/product` 进入 `filters`

参考实现：

```python
result = await self.memory.search(
    query_text,
    user_id=req.user_id,
    agent_id=req.assistant_id if req.retrieve_range == "session" else None,
    run_id=req.group_id if req.retrieve_range == "session" else None,
    limit=req.top_k or self.conf.mem0.top_k_default,
    filters=filters,
)
```

**Step 4: 在 runtime 内实现 `build_formatted_prompt()`**

第一版格式化规则保持简单，但函数独立：

```python
def build_formatted_prompt(self, memories, req):
    user_name = req.user_name or "User"
    bot_name = req.bot_name or "Assistant"
    lines = []
    for idx, item in enumerate(memories, start=1):
        role_name = user_name if item.role == "user" else bot_name
        lines.append(f"{idx}. [{role_name}] {item.content}")
    return "\n".join(lines)
```

先不要试图把这一步塞进 mem0 内核。  
后续如果要“按请求动态影响事实抽取 prompt”，再单独改 `/data/shi/repos/mem0`。

**Step 5: 运行最小单链路验证**

Run:

```bash
cd /data/shi/online/release/light_memory
CONF_FILE=configs/light_memory.dev.real.toml poetry run python - <<'PY'
import asyncio
from config import conf
from mem0_runtime import Mem0Runtime
from schema import MemoryRequest, MemoryRetrieveRequest, MessageIn

async def main():
    rt = Mem0Runtime(conf)
    await rt.startup()
    await rt.write(MemoryRequest(user_id="u1", assistant_id="bot1", product="demo", group_id="g1", user_name="Tom", bot_name="Amy", msgs=[MessageIn(role="user", text="我喜欢喝拿铁")]))
    rsp = await rt.retrieve(MemoryRetrieveRequest(user_id="u1", assistant_id="bot1", product="demo", group_id="g1", user_name="Tom", bot_name="Amy", query="喝什么", msgs=[]))
    print(rsp.formatted_prompt)
    await rt.shutdown()

asyncio.run(main())
PY
```

Expected: 能打印出非空 `formatted_prompt`，且不抛异常。

**Step 6: Commit**

```bash
git -C /data/shi/online/release/light_memory add mem0_runtime.py schema.py
git -C /data/shi/online/release/light_memory commit -m "feat: add mem0-backed memory runtime"
```

### Task 6: 搭 FastAPI 入口并跑真实接口

**Files:**
- Create: `/data/shi/online/release/light_memory/server.py`
- Optional Modify: `/data/shi/online/release/light_memory/pyproject.toml`

**Step 1: 写 `server.py`**

结构保持根目录单文件入口：

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException

from config import conf
from mem0_runtime import Mem0Runtime
from schema import MemoryRequest, MemoryRetrieveRequest

runtime = Mem0Runtime(conf)

@asynccontextmanager
async def lifespan(app: FastAPI):
    await runtime.startup()
    try:
        yield
    finally:
        await runtime.shutdown()

app = FastAPI(lifespan=lifespan)

@app.get("/health")
async def health():
    return {"status": "ok", "runtime_key": conf.runtime.runtime_key}

@app.post("/memory/write")
async def memory_write(req: MemoryRequest):
    return await runtime.write(req)

@app.post("/memory/retrieve")
async def memory_retrieve(req: MemoryRetrieveRequest):
    return await runtime.retrieve(req)
```

异常统一转成 `HTTPException(status_code=500, detail=str(err))`，但日志里保留完整 traceback。

**Step 2: 真实启动服务**

Run:

```bash
cd /data/shi/online/release/light_memory
CONF_FILE=configs/light_memory.dev.real.toml poetry run uvicorn server:app --host 0.0.0.0 --port 8091
```

Expected: 服务启动成功，startup 完成 qdrant collection 校验、sqlite 文件锁和 mem0 初始化。

**Step 3: 真实接口验证**

Run:

```bash
curl http://127.0.0.1:8091/health
```

Expected:

```json
{"status":"ok","runtime_key":"light-memory-dev-mem0"}
```

Run:

```bash
curl -X POST http://127.0.0.1:8091/memory/write \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id":"u1",
    "assistant_id":"bot1",
    "product":"demo",
    "group_id":"g1",
    "user_name":"Tom",
    "bot_name":"Amy",
    "msgs":[{"role":"user","text":"我最近爱喝拿铁","ts_ms":1710000000000}]
  }'
```

Run:

```bash
curl -X POST http://127.0.0.1:8091/memory/retrieve \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id":"u1",
    "assistant_id":"bot1",
    "product":"demo",
    "group_id":"g1",
    "user_name":"Tom",
    "bot_name":"Amy",
    "query":"Tom 最近喝什么",
    "msgs":[]
  }'
```

Expected: 返回 `memories` 和非空 `formatted_prompt`。

**Step 4: Commit**

```bash
git -C /data/shi/online/release/light_memory add server.py
git -C /data/shi/online/release/light_memory commit -m "feat: add light memory fastapi service"
```

### Task 7: 补启动说明，固定正式入口

**Files:**
- Create: `/data/shi/online/release/light_memory/README.md`

**Step 1: 写最小运行说明**

只写正式入口，不写临时旁路：

```md
## Run

```bash
cd /data/shi/online/release/light_memory
CONF_FILE=configs/light_memory.dev.real.toml poetry run uvicorn server:app --host 0.0.0.0 --port 8091
```

## API

- `GET /health`
- `POST /memory/write`
- `POST /memory/retrieve`
```

要明确写上：

- 同一 `collection_name` 不要被不同配置混用
- 同一 `history_db_path` 不要被两个服务共享
- 需要并发跑不同模型时，起多个服务，每个服务用不同 `CONF_FILE`
- 如果已有 qdrant collection 的维度或距离类型不匹配，服务会在 startup 直接失败
- `prompt/fact_prompt.txt` 和 `prompt/update_prompt.txt` 会在 startup 时读入，并映射到 mem0 的自定义 fact/update prompt

**Step 2: 手工回看文档和配置一致性**

检查：

- README 里的启动命令和真实命令一致
- 端口、配置文件名、接口路径一致

**Step 3: Commit**

```bash
git -C /data/shi/online/release/light_memory add README.md
git -C /data/shi/online/release/light_memory commit -m "docs: add light memory run instructions"
```

### Task 8: 最终联调和收尾检查

**Files:**
- Check: `/data/shi/online/release/light_memory/server.py`
- Check: `/data/shi/online/release/light_memory/mem0_runtime.py`
- Check: `/data/shi/online/release/light_memory/config.py`
- Check: `/data/shi/online/release/light_memory/schema.py`

**Step 1: 跑一次完整真实链路**

Run:

```bash
cd /data/shi/online/release/light_memory
CONF_FILE=configs/light_memory.dev.real.toml poetry run uvicorn server:app --host 0.0.0.0 --port 8091
```

再按 Task 5 的 `curl` 写入 / 检索一次。

**Step 2: 核对运行时约束**

手工检查：

- 已有 qdrant collection 的维度不匹配时，startup 会失败
- 已有 qdrant collection 的距离类型不是 `cosine` 时，startup 会失败
- `history_db_path.lock` 被创建并在进程结束后释放
- `formatted_prompt` 确实使用了 `user_name` / `bot_name`
- 全程没有 `/configure`

**Step 3: 记录后续升级点，不在本次实现**

明确列出但不实现：

- mem0 按请求动态注入 `user_name` / `bot_name` 到 fact extraction prompt
- 第二种 memory backend
- admin/delete/reset/history 接口

**Step 4: 落实真实闭环测试清单**

本次默认不新增 pytest。  
测试方案直接复用当前真实入口 `run_memory_simulator.py run` 的分轮逻辑和真实 API key，不走 mock，不走 TDD。

核心背景：

- 当前真实链路会先把一条 history 做 `normalize + merge consecutive messages`
- 然后按 `window_size=10` 切成一轮一轮的输入
- 每个 conversation 最多执行 `max_rounds`
- `--max-size` 生效时，只读前 `20x` 范围再随机抽样

后续对 `light_memory` 的验证，也必须沿用这条逻辑，而不是随手构造几条 curl 请求就算完成。

至少执行下面 3 组真实检查：

1. 最小单轮真请求检查

直接用当前在跑的命令，缩成 1 个 conversation、1 轮、单并发：

```bash
cd /data/shi/repos/test_ai_memory_framework
poetry run python run_memory_simulator.py run \
  --input-file data/chaiting_model175_long_context.raw.merge.ctx_gt200.h1k.jsonl \
  --fact-prompt-file prompts/fact_lab/v3.1.txt \
  --update-prompt-file prompts/update_lab/update_v3.2.txt \
  --model-name gpt-oss-120b-fast \
  --llm-channel new_api \
  --output-dir outputs/memory_simulator \
  --max-size 1 \
  --max-rounds 1 \
  --task-workers 1 \
  --max-workers 1 \
  --use-filp-prefix
```

Expected:

- 发出真实 LLM 请求
- 结果文件里有 1 条 round 结果
- `fact_raw_response` 非空
- `update_raw_response` 非空
- `error` 为空

2. 单 conversation 多轮闭环检查

保持真实 prompt、真实模型和真实 key，只放大到 1 个 conversation、5 轮：

```bash
cd /data/shi/repos/test_ai_memory_framework
poetry run python run_memory_simulator.py run \
  --input-file data/chaiting_model175_long_context.raw.merge.ctx_gt200.h1k.jsonl \
  --fact-prompt-file prompts/fact_lab/v3.1.txt \
  --update-prompt-file prompts/update_lab/update_v3.2.txt \
  --model-name gpt-oss-120b-fast \
  --llm-channel new_api \
  --output-dir outputs/memory_simulator \
  --max-size 1 \
  --max-rounds 5 \
  --task-workers 1 \
  --max-workers 1 \
  --use-filp-prefix
```

Expected:

- 同一个 `case_id` 下连续产出 5 轮结果
- `retrieved_old_memories` 在后续轮次逐步出现
- `memory_before` / `memory_after` 呈现轮间累积，而不是每轮清空
- 没有中途 round 丢失或 error

3. 小规模并发真请求检查

在确认单 case 闭环没问题后，再做小规模并发：

```bash
cd /data/shi/repos/test_ai_memory_framework
poetry run python run_memory_simulator.py run \
  --input-file data/chaiting_model175_long_context.raw.merge.ctx_gt200.h1k.jsonl \
  --fact-prompt-file prompts/fact_lab/v3.1.txt \
  --update-prompt-file prompts/update_lab/update_v3.2.txt \
  --model-name gpt-oss-120b-fast \
  --llm-channel new_api \
  --output-dir outputs/memory_simulator \
  --max-size 3 \
  --max-rounds 2 \
  --task-workers 2 \
  --max-workers 2 \
  --use-filp-prefix
```

Expected:

- 没有 API key / 网关配置错误
- 没有并发导致的结果文件损坏
- 没有 round 丢失
- 没有大面积 429 / timeout / request error

后续 `light_memory` 服务接入后，验证方式也按同一原则：

- 选 1 条真实 conversation
- 用同样的 10-message window 切轮逻辑喂给服务
- 保证 fact/update 走真实 LLM 请求
- 对比服务返回和 simulator 当前链路的关键字段

这 3 组真实检查都跑完，才算本次实现完成。

**Step 5: 最终 Commit**

```bash
git -C /data/shi/online/release/light_memory status
```

Expected: 工作区干净，或只剩用户明确保留的改动。
