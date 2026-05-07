# Accursh Timeline Memory Design Draft

**Goal:** 为 `accursh` 增加 `session` 级别的 `timeline_memory` 能力。该能力基于现有 fact 库做增量提取，向用户展示“这段时间里和 AI 的重要记忆”，同时提供独立的用户侧 CRUD。底层 fact 仍然保留为真源，不对用户开放 CRUD。

**Status:** 草稿，内容以当前讨论结论为准，覆盖此前未定或已被否掉的方案。

## 1. 已确认的核心决策

| 主题 | 结论 |
|------|------|
| 聚合范围 | `session` 级：`user_id + assistant_id + group_id` |
| Timeline 形态 | 多条节点，按时间排序展示，最新在前 |
| 节点内容 | 无标题，只有一段短文本 |
| 节点时间 | 取 `timeline_memory` 的生成时间 |
| 用户能力 | 只开放 `timeline_memory` CRUD，不开放 fact CRUD |
| 系统生成策略 | `append-only`，只追加新节点，不自动修改旧节点 |
| 触发条件 | 只看“自上次 checkpoint 之后累计新增 fact 数”是否超过阈值 |
| 触发方式 | 同步触发，挂在 `/memory/write` 成功之后 |
| Timeline 数据存储 | 业务表 + 向量库双写 |
| 向量检索文本 | 基于 `display_content` |
| 删除语义 | 用户删除时，直接删除业务表记录和向量记录，不做向量层软删除 |
| `/memory/retrieve` | 支持 `fact / timeline / all`，默认 `all` |
| retrieve 返回结构 | 混合在同一个 `memories` 列表中 |
| `formatted_prompt` | 通过独立格式化函数处理，不在本草稿中定死具体拼装规则 |

## 2. 职责分层

### 2.1 `light-mem0` 的职责

`light-mem0` 继续作为统一记忆底座，负责：

- fact 真源的抽取、更新判定、向量写入、history 记录
- timeline 记忆的向量写入、更新、删除、检索底座能力
- 通过 payload 字段隔离不同 memory layer

`light-mem0` 不负责：

- timeline 的产品触发策略
- timeline 的 checkpoint 管理
- 用户侧 timeline CRUD 语义

### 2.2 `light_memory` 的职责

`light_memory` 作为产品接入层，负责：

- 在 `/memory/write` 成功后做 timeline 触发判断
- 维护 `timeline_checkpoint`
- 从 fact 层取未消费窗口并生成新的 timeline 节点
- 维护面向用户的 `timeline_memory` 业务表
- 提供 `/timeline-memory/*` 独立 CRUD 接口
- 在 `/memory/retrieve` 中根据 `retrieve_type` 决定查 fact、timeline 或 all

## 3. Memory Layer 设计

fact 和 timeline 可以进入同一个向量 collection，但必须做显式隔离。

建议增加的 payload 字段：

```json
{
  "memory_layer": "fact | timeline",
  "memory_type": "default | timeline_memory"
}
```

### 3.1 为什么必须隔离

当前 fact update 主链路在查“旧记忆”时，只按 `user_id / agent_id / run_id` 过滤。如果 timeline 也写入同一个 collection，但不额外区分 layer，则 timeline 结果会混入 fact update 判定，污染 `ADD / UPDATE / DELETE` 决策。

因此必须满足：

- fact update 判定链路只看 `fact layer`
- timeline 检索只看 `timeline layer`
- `/memory/retrieve` 才允许按 `retrieve_type` 选择 `fact / timeline / all`

## 4. Timeline 数据模型

### 4.1 `timeline_memory` 业务表

建议最小字段：

- `id`
- `user_id`
- `assistant_id`
- `group_id`
- `product`
- `raw_content`
- `display_content`
- `generated_at`
- `updated_at`
- `source_type`
- `source_fact_ids`

字段语义：

- `raw_content`
  系统首次生成的原始文案。用户手工创建时初始化为创建内容，后续不被用户编辑覆盖。
- `display_content`
  当前对用户展示的文本，也是向量检索和 embedding 使用的文本。
- `generated_at`
  节点生成时间，也是 timeline 排序时间。
- `updated_at`
  用户编辑后的更新时间。
- `source_type`
  取值建议：`system` / `manual`
- `source_fact_ids`
  记录这条 timeline 节点来源于哪些 fact，便于排查和后续分析。

### 4.2 `timeline_checkpoint` 状态表

每个 `session` 一行，用来记录 timeline 的增量消费进度。

建议最小字段：

- `user_id`
- `assistant_id`
- `group_id`
- `last_timeline_id`
- `last_generated_at`
- `last_consumed_fact_created_at`
- `last_consumed_fact_id`
- `updated_at`

该表是消费游标，不是生成日志。第一版不做额外 generation log。

## 5. Timeline 生成流程

### 5.1 总流程

`/memory/write` 成功写入 fact 后：

1. 读取当前 session 的 `timeline_checkpoint`
2. 查询“自上次 checkpoint 之后新增的 fact”
3. 如果新增 fact 数未达阈值，结束
4. 如果达到阈值，取这批未消费 fact
5. 调用 timeline summary prompt，生成一条新的 timeline 短文本
6. 写入 `timeline_memory` 业务表
7. 同步写入向量库，payload 标记为 `timeline layer`
8. 成功后推进 `timeline_checkpoint`

### 5.2 关键约束

- 只消费 checkpoint 之后的 fact，不回看旧窗口
- 每次只生成一条新的 timeline 节点
- 不自动更新旧 timeline 节点
- 只有在 timeline 节点和向量双写成功后，才推进 checkpoint
- 如果生成失败或写入失败，不推进 checkpoint，下次允许重试

## 6. Fact 获取方式

第一版建议基于已有 fact 存储做时间窗口过滤：

- 优先按 `created_at > last_consumed_fact_created_at` 过滤
- 为了降低边界重复或漏消费风险，建议同时记录并使用 `last_consumed_fact_id`

这要求底层向量过滤能力支持：

- 单独 `gte`
- 单独 `lte`
- 必要时支持 `gt` / `lt`

当前 Qdrant 过滤实现只覆盖 `gte + lte` 同时存在的情况，第一版需要补齐。

## 7. Timeline CRUD 设计

用户侧独立接口，不复用 `/memory/write`。

建议提供：

- `POST /timeline-memory/list`
- `POST /timeline-memory/create`
- `POST /timeline-memory/update`
- `POST /timeline-memory/delete`

### 7.1 `list`

- 输入：`user_id / assistant_id / group_id / product`
- 返回：当前 session 下的 timeline 节点
- 排序：`generated_at desc`

### 7.2 `create`

- 用户手工新增一条 timeline 节点
- `raw_content = display_content = 用户输入`
- 同步写业务表和向量库

### 7.3 `update`

- 用户修改 `display_content`
- 保留 `raw_content`
- 同步更新向量库中的文本与 embedding

### 7.4 `delete`

- 删除业务表记录
- 同步删除向量库中的对应记录

## 8. `/memory/retrieve` 设计

`/memory/retrieve` 保持 Agent 向接口，不作为用户前端 timeline 展示接口。

### 8.1 `retrieve_type`

建议支持：

- `fact`
- `timeline`
- `all`

默认值：

- `all`

### 8.2 返回结构

- 返回仍然保持单个 `memories` 列表
- fact 和 timeline 结果混合返回
- 通过 `memory_layer` 或 `memory_type` 区分来源

### 8.3 `formatted_prompt`

不在当前草稿中定死拼装规则。  
后续通过独立格式化函数，按 `fact / timeline / all` 分支分别处理。

## 9. 配置建议

建议在配置中增加可选的 `[timeline]` 段：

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

建议点：

- timeline 是可选能力，不应进入全局 required 配置
- 阈值按产品配置
- 第一版只暴露 fact 阈值，不引入消息数阈值

## 10. 与旧方案的明确取舍

本草稿明确否掉以下方案：

- 不使用“累计消息数 OR 新增 fact 数”的双触发
- 不使用 trigger counter + reset_at 模型
- 不让 timeline 自然混入 fact update 检索
- 不在向量 payload 上加 `status`
- 不做 timeline 的自动更新旧节点逻辑
- 不把 `/memory/retrieve` 改造成用户前端 timeline 展示接口

## 11. 第一版最小实施项

### 11.1 `light-mem0`

- 为 timeline 增加向量 CRUD 能力
- 为检索增加 `memory_layer` 过滤支持
- fact update 判定链路强制只查 `fact layer`
- 补齐 Qdrant 单边时间过滤能力

### 11.2 `light_memory`

- 增加 `timeline_memory` 业务表
- 增加 `timeline_checkpoint` 状态表
- 在 `write()` 末尾增加同步触发逻辑
- 增加 `/timeline-memory/*` 接口
- 扩展 `/memory/retrieve` 的 `retrieve_type`
- 增加 timeline prompt 与对应配置

## 12. 仍待实现时再落细的点

- `formatted_prompt` 在 `all` 模式下的具体拼装形式
- timeline summary prompt 的最终文本
- `MemoryItem` 对 timeline 记录的字段映射细节
- `timeline_memory` 业务表是否保留分页字段与额外索引
