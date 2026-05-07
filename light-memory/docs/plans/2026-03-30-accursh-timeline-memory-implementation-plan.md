# Accursh Timeline Memory Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为 `accursh` 实现基于现有 fact 库的 `session` 级 `timeline_memory` 能力，支持同步生成、用户侧 CRUD，以及 `/memory/retrieve` 的 `fact / timeline / all` 检索。

**Architecture:** `light-mem0` 继续作为统一记忆底座，负责 fact/timeline 的向量存储、检索过滤和 timeline 向量 CRUD；`light_memory` 负责产品级触发逻辑、checkpoint 管理、timeline 业务表和用户接口。timeline 与 fact 进入同一个向量 collection，但通过 `memory_layer` / `memory_type` 显式隔离，确保 fact update 判定链路只消费 fact layer。

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, SQLite, Qdrant, 本地 path 依赖 `light-mem0`, Poetry

---

### Task 1: 为 Qdrant 增加 timeline 所需的过滤与索引能力

**Files:**
- Modify: `/data/shi/online/release/light-mem0/mem0/vector_stores/qdrant.py`

**Step 1: 扩展 payload 索引字段**

将 `_create_filter_indexes()` 中的索引字段从：

```python
common_fields = ["user_id", "agent_id", "run_id", "actor_id"]
```

扩展为：

```python
common_fields = [
    "user_id",
    "agent_id",
    "run_id",
    "actor_id",
    "memory_layer",
    "memory_type",
]
```

**Step 2: 扩展 `_create_filter()` 支持单边范围过滤**

将当前仅支持 `gte + lte` 同时存在的逻辑：

```python
if isinstance(value, dict) and "gte" in value and "lte" in value:
    conditions.append(FieldCondition(key=key, range=Range(gte=value["gte"], lte=value["lte"])))
else:
    conditions.append(FieldCondition(key=key, match=MatchValue(value=value)))
```

改为支持 `gte`、`lte`、`gt`、`lt` 单独或组合存在：

```python
if isinstance(value, dict):
    range_kwargs = {}
    for op in ("gte", "lte", "gt", "lt"):
        if op in value:
            range_kwargs[op] = value[op]
    if range_kwargs:
        conditions.append(FieldCondition(key=key, range=Range(**range_kwargs)))
        continue

conditions.append(FieldCondition(key=key, match=MatchValue(value=value)))
```

**Step 3: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light-mem0
python -m py_compile mem0/vector_stores/qdrant.py
```

Expected: 无输出，退出码为 0。

**Step 4: Commit**

```bash
git -C /data/shi/online/release/light-mem0 add mem0/vector_stores/qdrant.py
git -C /data/shi/online/release/light-mem0 commit -m "feat: extend qdrant filters for timeline memory"
```

### Task 2: 在 `light-mem0` 中增加 fact/timeline layer 隔离

**Files:**
- Modify: `/data/shi/online/release/light-mem0/mem0/memory/main.py`

**Step 1: 为 fact 写入补默认 layer metadata**

在 fact 写入路径传入或补齐：

```python
per_msg_meta["memory_layer"] = "fact"
per_msg_meta["memory_type"] = per_msg_meta.get("memory_type") or "default"
```

以及在 infer 路径里，真正进入 `_create_memory()` / `_update_memory()` 的 metadata 中补齐：

```python
metadata.setdefault("memory_layer", "fact")
metadata.setdefault("memory_type", "default")
```

**Step 2: 在 fact update 判定链路强制只查 fact**

将旧记忆搜索过滤从：

```python
search_filters = {}
if filters.get("user_id"):
    search_filters["user_id"] = filters["user_id"]
if filters.get("agent_id"):
    search_filters["agent_id"] = filters["agent_id"]
if filters.get("run_id"):
    search_filters["run_id"] = filters["run_id"]
```

改为：

```python
search_filters = {"memory_layer": "fact"}
if filters.get("user_id"):
    search_filters["user_id"] = filters["user_id"]
if filters.get("agent_id"):
    search_filters["agent_id"] = filters["agent_id"]
if filters.get("run_id"):
    search_filters["run_id"] = filters["run_id"]
```

**Step 3: 确保 `_create_memory()` / `_update_memory()` 保留 layer 字段**

检查并保证 metadata 进入 `_sanitize_metadata_for_storage()` 后，不会丢失：

- `memory_layer`
- `memory_type`
- `timeline_id`
- `product`

不需要新增新的 transient key。

**Step 4: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light-mem0
python -m py_compile mem0/memory/main.py
```

Expected: 无输出，退出码为 0。

**Step 5: Commit**

```bash
git -C /data/shi/online/release/light-mem0 add mem0/memory/main.py
git -C /data/shi/online/release/light-mem0 commit -m "feat: isolate fact and timeline memory layers"
```

### Task 3: 在 `light-mem0` 中增加 timeline 向量 CRUD 方法

**Files:**
- Modify: `/data/shi/online/release/light-mem0/mem0/memory/main.py`

**Step 1: 增加 timeline create 方法**

在 `AsyncMemory` 中新增：

```python
async def create_timeline_memory(
    self,
    *,
    timeline_id: str,
    display_content: str,
    user_id: str,
    agent_id: str,
    run_id: str | None,
    product: str,
    raw_content: str,
    generated_at: str,
) -> dict:
    metadata = {
        "user_id": user_id,
        "agent_id": agent_id,
        "run_id": run_id,
        "product": product,
        "timeline_id": timeline_id,
        "raw_content": raw_content,
        "memory_layer": "timeline",
        "memory_type": "timeline_memory",
        "created_at": generated_at,
    }
    embeddings = await asyncio.to_thread(
        _call_with_request_timing,
        "embedding",
        self.embedding_model.embed,
        display_content,
        "add",
    )
    self.vector_store.insert(
        vectors=[embeddings],
        ids=[timeline_id],
        payloads=[{**metadata, "data": display_content, "hash": hashlib.md5(display_content.encode()).hexdigest()}],
    )
    return {"id": timeline_id, "memory": display_content, "event": "ADD"}
```

**Step 2: 增加 timeline update 方法**

新增：

```python
async def update_timeline_memory(
    self,
    *,
    timeline_id: str,
    display_content: str,
    raw_content: str,
) -> dict:
    existing = self.vector_store.get(vector_id=timeline_id)
    payload = dict(existing.payload)
    payload["data"] = display_content
    payload["raw_content"] = raw_content
    payload["updated_at"] = datetime.now(pytz.timezone("US/Pacific")).isoformat()
    payload["hash"] = hashlib.md5(display_content.encode()).hexdigest()
    embeddings = await asyncio.to_thread(
        _call_with_request_timing,
        "embedding",
        self.embedding_model.embed,
        display_content,
        "update",
    )
    self.vector_store.update(vector_id=timeline_id, vector=embeddings, payload=payload)
    return {"id": timeline_id, "memory": display_content, "event": "UPDATE"}
```

**Step 3: 增加 timeline delete 方法**

新增：

```python
async def delete_timeline_memory(self, *, timeline_id: str) -> dict:
    await asyncio.to_thread(self.vector_store.delete, timeline_id)
    return {"id": timeline_id, "event": "DELETE"}
```

**Step 4: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light-mem0
python -m py_compile mem0/memory/main.py
```

Expected: 无输出，退出码为 0。

**Step 5: Commit**

```bash
git -C /data/shi/online/release/light-mem0 add mem0/memory/main.py
git -C /data/shi/online/release/light-mem0 commit -m "feat: add timeline vector crud methods"
```

### Task 4: 在 `light_memory` 中增加 timeline 存储层

**Files:**
- Create: `/data/shi/online/release/light_memory/timeline_store.py`

**Step 1: 新建 `TimelineStore` 并初始化 SQLite**

写入最小结构：

```python
import json
import sqlite3
import threading
from typing import Any


class TimelineStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._create_tables()
```

**Step 2: 创建 `timeline_memory` 与 `timeline_checkpoint` 两张表**

```sql
CREATE TABLE IF NOT EXISTS timeline_memory (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    assistant_id TEXT NOT NULL,
    group_id TEXT,
    product TEXT NOT NULL,
    raw_content TEXT NOT NULL,
    display_content TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    updated_at TEXT,
    source_type TEXT NOT NULL,
    source_fact_ids TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS timeline_checkpoint (
    user_id TEXT NOT NULL,
    assistant_id TEXT NOT NULL,
    group_id TEXT,
    last_timeline_id TEXT,
    last_generated_at TEXT,
    last_consumed_fact_created_at TEXT,
    last_consumed_fact_id TEXT,
    updated_at TEXT,
    PRIMARY KEY (user_id, assistant_id, group_id)
);
```

**Step 3: 增加最小存储方法**

至少实现：

```python
def create_timeline_memory(...)
def list_timeline_memories(...)
def get_timeline_memory(...)
def update_timeline_memory_display(...)
def delete_timeline_memory(...)
def get_checkpoint(...)
def upsert_checkpoint(...)
```

说明：

- `source_fact_ids` 先以 JSON text 存储
- `list_timeline_memories()` 按 `generated_at DESC`
- `delete_timeline_memory()` 直接物理删除记录

**Step 4: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light_memory
poetry run python -m py_compile timeline_store.py
```

Expected: 无输出，退出码为 0。

**Step 5: Commit**

```bash
git -C /data/shi/online/release/light_memory add timeline_store.py
git -C /data/shi/online/release/light_memory commit -m "feat: add timeline sqlite store"
```

### Task 5: 扩展配置与 prompt

**Files:**
- Modify: `/data/shi/online/release/light_memory/config.py`
- Modify: `/data/shi/online/release/light_memory/configs/light_memory.dev.toml`
- Modify: `/data/shi/online/release/light_memory/configs/light_memory.prod.toml`
- Create: `/data/shi/online/release/light_memory/prompt/timeline_summary_prompt.txt`

**Step 1: 让 `config.py` 支持可选的 `[timeline]` 段**

要求：

- 不把 timeline 放入 `required_fields`
- 保持 `conf.timeline` 缺失时系统仍能启动

建议增加辅助函数：

```python
def has_timeline_conf() -> bool:
    return hasattr(conf, "timeline")
```

**Step 2: 在配置文件中加入 timeline 配置**

`configs/light_memory.dev.toml` 和 `configs/light_memory.prod.toml` 增加：

```toml
[timeline]
enabled = true
db_path = "./data/timeline.dev.db"
summary_prompt_file = "./prompt/timeline_summary_prompt.txt"
default_fact_threshold = 5

[timeline.products.accursh]
enabled = true
fact_threshold = 3
```

**Step 3: 新增 timeline prompt 文件**

最小内容：

```text
你是一个 timeline 记忆摘要助手。
请根据给定的 fact 列表，输出一条简短、自然、可直接展示给用户的 timeline 文本。
要求：
1. 只输出一条短文本，不输出解释。
2. 不要输出标题。
3. 保持信息集中，避免堆砌细节。
4. 使用与输入一致的语言。
```

**Step 4: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light_memory
poetry run python -m py_compile config.py
```

Expected: 无输出，退出码为 0。

**Step 5: Commit**

```bash
git -C /data/shi/online/release/light_memory add config.py configs/light_memory.dev.toml configs/light_memory.prod.toml prompt/timeline_summary_prompt.txt
git -C /data/shi/online/release/light_memory commit -m "feat: add timeline memory config and prompt"
```

### Task 6: 扩展 schema，加入 timeline 请求响应结构

**Files:**
- Modify: `/data/shi/online/release/light_memory/schema.py`

**Step 1: 启用 `retrieve_type` 的实际语义**

将：

```python
retrieve_type: Optional[str] = "default"
```

改为：

```python
retrieve_type: Optional[str] = "all"  # fact / timeline / all
```

**Step 2: 为 `MemoryItem` 增加 layer 区分字段**

在 `MemoryItem` 中新增：

```python
memory_layer: Optional[str] = ""
```

**Step 3: 新增 timeline 接口 schema**

增加：

```python
class TimelineListRequest(BaseModel):
    user_id: str
    assistant_id: str
    product: str
    group_id: Optional[str] = None


class TimelineCreateRequest(BaseModel):
    user_id: str
    assistant_id: str
    product: str
    group_id: Optional[str] = None
    content: str


class TimelineUpdateRequest(BaseModel):
    timeline_id: str
    display_content: str


class TimelineDeleteRequest(BaseModel):
    timeline_id: str


class TimelineItem(BaseModel):
    timeline_id: str
    raw_content: str
    display_content: str
    source_type: str
    generated_at: str
    updated_at: Optional[str] = None


class TimelineListResponse(BaseModel):
    items: List[TimelineItem] = Field(default_factory=list)


class TimelineMutationResponse(BaseModel):
    timeline_id: str
    status: str = "ok"
```

**Step 4: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light_memory
poetry run python -m py_compile schema.py
```

Expected: 无输出，退出码为 0。

**Step 5: Commit**

```bash
git -C /data/shi/online/release/light_memory add schema.py
git -C /data/shi/online/release/light_memory commit -m "feat: add timeline memory schemas"
```

### Task 7: 在 runtime 中接入 timeline store、同步触发和 CRUD

**Files:**
- Modify: `/data/shi/online/release/light_memory/mem0_runtime.py`
- Modify: `/data/shi/online/release/light_memory/schema.py`
- Create: `/data/shi/online/release/light_memory/timeline_store.py` (from Task 4)

**Step 1: 在 `Mem0Runtime.__init__()` 中增加 timeline 组件**

增加：

```python
self.timeline_store = None
self.timeline_prompt = ""
```

**Step 2: 在 `startup()` 中初始化 timeline 能力**

增加：

```python
if getattr(conf, "timeline", None) and getattr(conf.timeline, "enabled", False):
    timeline_db_path = resolve_conf_path(conf.timeline.db_path)
    if timeline_db_path is not None:
        timeline_db_path.parent.mkdir(parents=True, exist_ok=True)
        self.timeline_store = TimelineStore(str(timeline_db_path))
    self.timeline_prompt = self._read_prompt(conf.timeline.summary_prompt_file)
```

**Step 3: 增加 timeline 辅助方法**

新增：

```python
def _timeline_enabled(self, product: str) -> bool: ...
def _get_timeline_fact_threshold(self, product: str) -> int: ...
def _build_timeline_filters(self, *, user_id: str, assistant_id: str, group_id: str | None) -> dict[str, Any]: ...
async def _retrieve_new_facts_since_checkpoint(...): ...
async def _generate_timeline_summary_text(...): ...
async def _maybe_generate_timeline(...): ...
```

其中：

- `_build_timeline_filters()` 固定包含 `memory_layer="fact"`
- `_generate_timeline_summary_text()` 直接调用当前 mem0 LLM
- `_maybe_generate_timeline()` 只在 product 启用时执行

**Step 4: 在 `write()` 成功后追加 timeline 生成逻辑**

在：

```python
response = await self.memory.add(...)
new_memories = [...]
return MemoryWriteResponse(...)
```

中间插入：

```python
await self._maybe_generate_timeline(req=req, write_response=response)
```

要求：

- 只在达到 fact 阈值时生成
- 生成成功后写业务表、写向量、更新 checkpoint
- 任何一步失败都不推进 checkpoint

**Step 5: 扩展 `retrieve()` 支持 `fact / timeline / all`**

实现策略：

- `fact`：只查 `memory_layer=fact`
- `timeline`：只查 `memory_layer=timeline`
- `all`：分别查两次后合并

建议新增：

```python
async def _retrieve_fact_memories(...)
async def _retrieve_timeline_memories(...)
def build_formatted_prompt_for_retrieve_type(...)
```

**Step 6: 增加 timeline CRUD 业务方法**

新增：

```python
async def timeline_list(self, req): ...
async def timeline_create(self, req): ...
async def timeline_update(self, req): ...
async def timeline_delete(self, req): ...
```

要求：

- `timeline_create()`：写业务表 + `create_timeline_memory()`
- `timeline_update()`：更新 `display_content` + `update_timeline_memory()`
- `timeline_delete()`：删业务表 + `delete_timeline_memory()`

**Step 7: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light_memory
poetry run python -m py_compile mem0_runtime.py timeline_store.py schema.py
```

Expected: 无输出，退出码为 0。

**Step 8: Commit**

```bash
git -C /data/shi/online/release/light_memory add mem0_runtime.py timeline_store.py schema.py
git -C /data/shi/online/release/light_memory commit -m "feat: wire timeline memory runtime flow"
```

### Task 8: 在 FastAPI 中暴露 timeline 接口

**Files:**
- Modify: `/data/shi/online/release/light_memory/server.py`
- Modify: `/data/shi/online/release/light_memory/schema.py`

**Step 1: 引入 timeline schema**

在 `server.py` 顶部补充导入：

```python
from schema import (
    MemoryRequest,
    MemoryRetrieveRequest,
    MemoryRetrieveResponse,
    MemoryWriteResponse,
    TimelineCreateRequest,
    TimelineDeleteRequest,
    TimelineListRequest,
    TimelineListResponse,
    TimelineMutationResponse,
    TimelineUpdateRequest,
)
```

**Step 2: 新增 4 个 timeline 路由**

新增：

```python
@app.post("/timeline-memory/list", response_model=TimelineListResponse)
@bind_log_id()
async def timeline_list(req: TimelineListRequest) -> TimelineListResponse:
    ...


@app.post("/timeline-memory/create", response_model=TimelineMutationResponse)
@bind_log_id()
async def timeline_create(req: TimelineCreateRequest) -> TimelineMutationResponse:
    ...


@app.post("/timeline-memory/update", response_model=TimelineMutationResponse)
@bind_log_id()
async def timeline_update(req: TimelineUpdateRequest) -> TimelineMutationResponse:
    ...


@app.post("/timeline-memory/delete", response_model=TimelineMutationResponse)
@bind_log_id()
async def timeline_delete(req: TimelineDeleteRequest) -> TimelineMutationResponse:
    ...
```

要求：

- 保持与现有接口相同的日志与异常处理风格
- `ValueError` 返回 400
- 其他异常返回 500

**Step 3: 运行最小静态检查**

Run:

```bash
cd /data/shi/online/release/light_memory
poetry run python -m py_compile server.py
```

Expected: 无输出，退出码为 0。

**Step 4: Commit**

```bash
git -C /data/shi/online/release/light_memory add server.py schema.py
git -C /data/shi/online/release/light_memory commit -m "feat: add timeline memory api routes"
```

### Task 9: 进行最小联调验证并补充文档

**Files:**
- Modify: `/data/shi/online/release/light_memory/README.md`
- Modify: `/data/shi/online/release/light_memory/docs/plans/2026-03-30-accursh-timeline-memory-design.md`

**Step 1: 在 README 中补充 timeline 能力说明**

补充：

- timeline 是 `accursh` 的 session 级能力
- 用户侧接口路径
- `/memory/retrieve` 的 `retrieve_type`

**Step 2: 将设计草稿中的状态标注为“进入实现计划”**

在设计草稿顶部增加一句：

```markdown
实现计划见：`docs/plans/2026-03-30-accursh-timeline-memory-implementation-plan.md`
```

**Step 3: 运行最小真实链路验证**

Run:

```bash
cd /data/shi/online/release/light_memory
CONF_FILE=configs/light_memory.dev.real.toml poetry run python -m py_compile server.py mem0_runtime.py schema.py timeline_store.py config.py
```

Expected: 无输出，退出码为 0。

**Step 4: Commit**

```bash
git -C /data/shi/online/release/light_memory add README.md docs/plans/2026-03-30-accursh-timeline-memory-design.md docs/plans/2026-03-30-accursh-timeline-memory-implementation-plan.md
git -C /data/shi/online/release/light_memory commit -m "docs: add accursh timeline memory implementation plan"
```

## 后续单独文档

本计划只覆盖开发实施步骤。  
详细测试策略、case 拆分、边界验证和联调矩阵，单独输出测试计划文档，不在这里展开。
