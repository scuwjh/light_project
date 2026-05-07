# 检索API增加 fact_extract_seq 游标过滤

## Goal

在记忆检索 API (`/memory/retrieve` 和 `/memory/raw-list`) 中增加一个可选的 `max_fact_extract_seq` 参数，用于在调试/模拟场景下，只检索指定序列号之前（含）写入的记忆，排除之后写入的记忆。

**场景**：用户已有线上1000条对话记录，想模拟第300条消息位置的记忆检索效果，此时不应检索到第300条之后提取的记忆。

## What I already know

### 现有机制
- 写入时通过 `_next_fact_extract_seq()` 为每个 session+product 分配递增序列号
- 序列号存储在 MySQL `fact_extract_counter` 表（`last_seq` 字段）
- 向量库 metadata 中已存储 `fact_extract_seq` 字段
- Qdrant 的 `_create_filter` 已支持范围过滤（`lte`, `gte`, `gt`, `lt`）

### 检索链路
1. `MemoryRetrieveRequest` → `retrieve()` → `_retrieve_fact_memories()` / `_retrieve_timeline_memories()`
2. `_retrieve_fact_memories()` 调用 `self.memory.search(filters={"memory_layer": "fact"})`
3. `self.memory.search()` → Qdrant `search()` → `_create_filter(filters)`
4. `raw_list()` 类似，调用 `self.memory.get_all(filters=...)`

### 关键：范围过滤已原生支持
Qdrant filter 已支持 `{"fact_extract_seq": {"lte": 300}}` 这种写法，不需要修改底层。

## Requirements

- `MemoryRetrieveRequest` 增加可选字段 `max_fact_extract_seq: Optional[int]`
- 传入该参数时，fact 检索的 filters 中追加 `{"fact_extract_seq": {"lte": max_fact_extract_seq}}`
- 不传时行为不变（向后兼容）
- 对 `retrieve` 和 `raw_list` 两个接口都生效
- timeline 检索暂不需要此过滤（timeline 有自己的时间维度过滤）

## Acceptance Criteria

- [ ] `MemoryRetrieveRequest` 增加 `max_fact_extract_seq` 字段
- [ ] `/memory/retrieve` 传入 `max_fact_extract_seq=300` 时只返回 seq ≤ 300 的 fact 记忆
- [ ] `/memory/raw-list` 同样支持
- [ ] 不传该参数时检索行为与之前一致
- [ ] timeline 检索不受影响

## Definition of Done

- 代码修改完成，lint 通过
- 用户确认真实请求测试通过

## Out of Scope

- timeline 检索的时间游标过滤（已有 `cursor_generated_at` 机制）
- 写入 API 的改动
- 前端/SDK 的对应修改

## Technical Notes

### 需修改文件
1. `schema.py` — `MemoryRetrieveRequest` 加字段
2. `mem0_runtime.py` — `retrieve()` / `raw_list()` / `_retrieve_fact_memories()` 传递 seq 过滤条件

### 改动量评估
极小改动，约 10 行代码。filters dict 中追加一个条件即可，底层 Qdrant 已原生支持范围过滤。
