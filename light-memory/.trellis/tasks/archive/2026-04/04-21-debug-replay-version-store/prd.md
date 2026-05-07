# Debug Replay Version Store for Fact + Anchor

## Goal

为 memory API 增加一个**仅调试场景启用**的版本化回放能力，解决 `max_extract_msg_cursor` 因 fact UPDATE 覆盖 metadata 导致历史回放失真的问题。

## Scope

1. 新增配置开关 `debug_replay.enabled`（默认 false）。
2. 开关开启时，对 fact 记忆动作（ADD/UPDATE/DELETE）写入额外版本存储（append-only）。
3. 开关开启时，对 memory anchor 更新写入额外版本记录（append-only）。
4. 将外部入参 `max_extract_msg_cursor` 的过滤逻辑迁移到版本存储回放逻辑：
   - `/memory/retrieve` fact 检索走版本快照 + 语义匹配
   - `/memory/raw-list` fact 列表走版本快照
5. 开关关闭时，保持当前线上逻辑不变（向后兼容）。

## Non-Goals

- 不修改 timeline 检索策略
- 不引入前端改动
- 不替换现有 history 表语义

## Design

### New Storage

- 新增 SQLite debug 表（基于当前 history db path）：
  - `debug_fact_versions`
  - `debug_anchor_versions`

### Fact Version Semantics

- 每次 write 结束后，按 mem0 返回动作逐条记录：
  - event: ADD / UPDATE / DELETE
  - logical_memory_id: 原 memory_id
  - content: 当前版本文本（DELETE 可为空）
  - fact_extract_seq / extract_msg_cursor
  - 会话过滤字段（user_id/assistant_id/group_id/product）
  - embedding（用于回放语义检索）

### Replay Retrieval

- 输入 `max_extract_msg_cursor=C` 时：
  1. 找到每个 logical_memory_id 在 `cursor<=C` 下最新版本
  2. 丢弃 latest event=DELETE
  3. `/memory/raw-list`：按 cursor 倒序返回
  4. `/memory/retrieve`：对候选版本做 embedding 相似度排序后返回 top_k

### Anchor Version Semantics

- 每次 write 前后读取 `memory_anchor_state`
- 若 anchor 内容变化，写一条 `debug_anchor_versions` 记录

## Acceptance

- 开关关闭：当前行为无变化
- 开关开启：
  - fact UPDATE 不再污染历史回放
  - `max_extract_msg_cursor` 在 retrieve/raw-list 下能回放到对应历史视图
  - anchor 更新有可追踪版本记录

## Validation

- 新增/更新单元测试覆盖版本存储读写与回放选择
- 运行现有测试（至少 `test_qdrant_filter.py`）
- 本地通过接口 smoke 测试：
  - 开关开/关各 1 轮
  - 检查 `max_extract_msg_cursor` 回放结果变化符合预期
