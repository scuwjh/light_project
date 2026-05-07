# brainstorm: export qdrant facts to json

## Goal

写一个一次性脚本，从 Qdrant 中导出所有 fact 类型的记忆，只提取 `text` 字段，输出为 JSON 文件，供后续分析使用。

## What I already know

* Qdrant 连接：`host=127.0.0.1`, `port=16335`
* 集合名：`light_memory_dev`（来自 `configs/light_memory.dev.real.toml`）
* Payload 中有 `text` 字段（在 `mem0/configs/prompts.py`、`vector_stores` 代码中均有体现）
* `memory_layer` 字段已创建索引，可高效过滤（值为 `"fact"`）
* 项目有 `.venv`，`qdrant_client` 已安装
* 现有脚本风格：放在项目根目录，如 `test_qdrant_filter.py`、`test_api.py`

## Assumptions (temporary)

* 需要过滤 `memory_layer = "fact"`，而不是导出集合中所有向量
* 输出文件放到项目根目录或 `tmp/` 下
* 数据量未知，需要分页 scroll 处理

## Open Questions

（已全部确认）

## Requirements

* 使用 `qdrant_client` 直接连接 Qdrant（无需初始化完整 mem0 栈）
* 自动列出所有 collection，逐一分页 scroll 导出
* 每条数据保留 `text` 和 `collection_name` 两个字段
* 输出格式为对象数组：`[{"text": "...", "collection_name": "..."}, ...]`
* 输出为 JSON 文件

## Acceptance Criteria (evolving)

* [ ] 脚本能成功连接 `127.0.0.1:16335`
* [ ] 导出的数据只包含 `text` 字段
* [ ] 支持全量分页导出（不漏数据）
* [ ] 输出 JSON 文件可正常被 Python/JS 等工具读取

## Definition of Done

* 脚本可直接运行，输出 JSON 文件
* 无额外依赖（只用已有的 qdrant_client）

## Out of Scope

* 不导出向量数据
* 不做数据转换或分析处理
* 不涉及写入操作

## Technical Notes

* 连接配置来自 `configs/light_memory.dev.real.toml`
* `scroll()` API 返回 `(points, next_page_offset)`，`next_page_offset` 为 None 时表示结束
* `memory_layer` 字段已建索引，过滤高效
* 脚本参考风格：`test_qdrant_filter.py`
