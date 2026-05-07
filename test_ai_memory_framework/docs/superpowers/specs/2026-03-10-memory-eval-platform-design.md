# Memory Eval Platform Design

**Date:** 2026-03-10

**Goal:** 将当前以写入测试脚本为主的实验方式，升级为一套可复现、可扩展、可视化对照的记忆系统评测平台，支持统一切分、8 个实验单元、3 个检索策略，以及前端对照页。

---

## 1. 背景

当前仓库已经有可运行的写入测试能力：
- `mem0` / `EverMemOS`
- `gpt-4o-mini` / `gpt-5-mini`
- `user_only` / `pair_slice`
- 并行调度、原始存储导出、基础结果汇总

但当前产物仍然偏“实验脚本输出”，尚未形成统一协议，导致后续三类工作无法稳定并行推进：
- 数据切分与基准生成
- 检索评测与策略扩展
- 前端对照展示

因此本设计的核心目标不是重写现有逻辑，而是把现有可复用能力沉淀进统一实验平台。

---

## 2. 总体目标

平台需要同时满足以下目标：

1. 基于原始对话数据，按 turn 生成统一、可复现的训练集与检索池。
2. 以固定规则运行 8 个实验单元。
3. 一次性交付 3 个 retrieval strategy。
4. 导出统一富结果集，供分析和前端共享。
5. 前端可直接对比左侧 CTX / query 与右侧 8 个实验单元的召回结果。
6. 后续新增 retrieval 入参方案时，只新增 strategy，而不是改动整条链路。

---

## 3. 实验单元定义

实验单元固定为 8 个：

1. `mem0 + gpt-4o-mini + user_only`
2. `mem0 + gpt-4o-mini + pair_slice`
3. `mem0 + gpt-5-mini + user_only`
4. `mem0 + gpt-5-mini + pair_slice`
5. `EverMemOS + gpt-4o-mini + user_only`
6. `EverMemOS + gpt-4o-mini + pair_slice`
7. `EverMemOS + gpt-5-mini + user_only`
8. `EverMemOS + gpt-5-mini + pair_slice`

命名约定统一使用：
- `framework__model__ingest_mode`
- 示例：`mem0__gpt-4o-mini__user_only`

---

## 4. 数据切分规则

### 4.1 切分粒度

统一按 turn 切分，而不是按原始 message 切分。

turn 的定义：
- 连续同角色消息合并为一个 turn。
- role 仅区分 `user` / `assistant`。

### 4.2 训练集与检索池切分

对于每条会话：

- 若 `turn_count >= 1000`
  - 前 `900 turn` 作为训练写入集
  - 后 `100 turn` 作为 retrieval 池
  - `split_mode = fixed_900_100`

- 若 `turn_count < 1000`
  - 按固定比例切分
  - 默认 `80%` 训练写入集，`20%` retrieval 池
  - `split_mode = adaptive_ratio`

### 4.3 Query 抽样

在 retrieval 池上进行固定随机抽样：
- 默认抽样比例：`30%`
- 必须记录 `seed`
- 同一批实验必须使用同一批 query 清单

### 4.4 Query 角色策略

双轨评测：
- 主评测：`user turn`
- 附加评测：少量 `assistant turn`

前端必须显式区分 query 角色。

---

## 5. 统一数据协议

平台共享 5 份标准文件。

### 5.1 `dataset_manifest.json`

记录整批实验元信息：
- 原始输入路径
- 生成时间
- 规则版本
- `seed`
- 实验单元列表
- retrieval strategy 列表
- 目录版本

### 5.2 `conversation_splits.json`

每条会话的标准化切分结果：
- `conversation_id`
- 全量 `turns`
- `train_turns`
- `retrieval_pool_turns`
- `query_turns`
- `split_mode`
- `stats`

### 5.3 `write_runs/<experiment_unit>.json`

每个实验单元的写入结果：
- 实验单元元信息
- 输入摘要
- 会话级写入统计
- 原始存储导出路径
- 错误列表

### 5.4 `retrieval_runs/<strategy>/<experiment_unit>.json`

每个 strategy、每个实验单元的检索结果：
- `query_id`
- `conversation_id`
- `query_role`
- `query_text`
- `query_turn_index`
- `ctx_window`
- `strategy_id`
- `strategy_version`
- `query_builder_type`
- `request_payload`
- `response_items`
- `timing_ms`
- `error`

### 5.5 `ui_view_model.json`

前端直接消费的派生层结果：
- 左侧 CTX / query 数据
- 右侧 8 个实验单元结果卡片
- strategy 标签
- 角色标签
- 调试附加信息

约束：
- `ui_view_model.json` 不是事实源
- 只从前面 4 份协议文件派生生成

---

## 6. Retrieval Strategy 设计

第一版必须完整实现 3 个 strategy。

### 6.1 `s1_raw_user_turn`

- 使用当前 query turn 文本直接检索
- 作为主基线策略

### 6.2 `s2_ctx_plus_query`

- 使用最近 CTX 片段与当前 query 组合成检索入参
- 用于测试上下文增强是否改善召回质量

### 6.3 `s3_assistant_turn_probe`

- 使用少量 assistant turn 作为 query
- 用于验证顾问话语是否也能触发有效召回

### 6.4 可插拔策略边界

每次检索由 4 段组成：
- `query source`
- `query builder`
- `framework adapter`
- `result normalizer`

新增策略时，只允许新增：
- 新的 `query builder`
- 新的 `strategy_id`

不允许改动：
- 事实源 schema
- 前端展示协议
- 既有实验单元命名

---

## 7. 三个子项目与职责边界

### 7.1 子项目 A：数据切分与实验清单生成

职责：
- 读取原始 JSONL
- 按 turn 归并
- 切分训练集与 retrieval 池
- 固定随机种子抽 query
- 输出基础协议文件

不负责：
- 框架调用
- 前端展示

### 7.2 子项目 B：写入与检索评测执行器

职责：
- 读取切分结果
- 跑 8 个实验单元写入
- 跑 3 个 retrieval strategy
- 导出标准化写入与检索结果

不负责：
- 切分规则定义
- 页面渲染

### 7.3 子项目 C：前端对照页

职责：
- 读取 `ui_view_model.json`
- 左侧展示 CTX / query
- 右侧展示 8 个实验单元检索结果
- 支持角色、strategy、实验单元切换

不负责：
- 直接调用底层记忆框架
- 重新计算检索逻辑

---

## 8. 前端信息架构

### 8.1 顶部控制栏

提供：
- 会话切换
- query 切换
- strategy 切换
- query 角色筛选
- 实验单元筛选

### 8.2 左侧面板

展示：
- 最近约 `23` 句 CTX
- 当前 query 高亮
- query 角色标签
- strategy 标签

### 8.3 右侧对照区

结构建议：
- 按框架分两列：`mem0` / `EverMemOS`
- 每列按模型分组：`gpt-4o-mini` / `gpt-5-mini`
- 每个模型下并排：`user_only` / `pair_slice`

每张卡片展示：
- 实验单元名
- Top K 检索结果
- 分数
- 结果条数
- 错误状态

### 8.4 调试抽屉

默认收起，展开后显示：
- request payload
- raw response
- timing
- error

---

## 9. 对现有代码的 Review 结论

### 9.1 建议保留

- `run_chat_jsonl_framework_tests.py`
  - 已验证的 `mem0` / `EverMemOS` 写入逻辑
  - `user_only` / `pair_slice` 构造逻辑
  - 原始存储导出逻辑

- `run_chat_jsonl_parallel_matrix.py`
  - 并行调度逻辑
  - 端口隔离
  - 作业汇总能力

### 9.2 建议拆分

- 数据切分逻辑从大脚本剥离
- framework adapter 独立封装
- retrieval 从临时测试脚本升级为标准执行器
- 输出格式从“实验输出”升级为“协议资产”

### 9.3 当前主要风险

1. 单文件职责过重
2. retrieval strategy 尚未成为一等公民
3. 前端消费 schema 未独立
4. 扩展新策略时容易造成脚本膨胀

---

## 10. 验收标准

### 10.1 数据层

- 每条会话都能稳定生成切分结果
- query 抽样可复现
- 所有 ID 稳定且可追溯

### 10.2 执行层

- 8 个实验单元可运行
- 3 个 retrieval strategy 可运行
- 写入与检索结果均可标准化导出

### 10.3 展示层

- 前端可读取统一 view model
- 可按会话、query、strategy、角色进行对照
- 能明确展示失败态和空召回

---

## 11. 第一版不做的事

- 自动化 LLM 打分
- 在线服务化或多租户平台化
- 通用多数据集平台
- 高级分析看板

第一版目标是把当前这份数据集、这两类框架、这 8 个实验单元和 3 个策略打透。
