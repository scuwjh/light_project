# Agent Assignment Templates

用于把三份实施计划直接下发给其他 Agent。每个模板都强调上下文、输入输出、边界和完成判定，方便后续 review。

---

## Template A: Memory Ingestion Eval

**任务标题**
实现统一的记忆入库评测流水线。

**背景**
当前仓库已有可运行的写入测试脚本：
- `run_chat_jsonl_framework_tests.py`
- `run_chat_jsonl_parallel_matrix.py`

它们已经证明 `mem0 / EverMemOS`、`gpt-4o-mini / gpt-5-mini`、`user_only / pair_slice` 可以运行。但现有逻辑把数据切分、框架调用、结果导出耦合在单个脚本里，后续 retrieval 和前端都无法稳定复用。

**目标**
把原始 JSONL 数据按 turn 切分，生成协议化资产，并稳定跑完 8 个实验单元的入库与原始存储导出。

**你必须遵循的规则**
- 按 turn 切分，不按原始 message 切分
- `turn_count >= 1000` 用 `900/100`
- `turn_count < 1000` 用 `80% / 20%` 自适应切分
- query 抽样要固定 seed，抽样比例 30%
- 保留现有已验证的框架调用逻辑，不要推倒重写
- 不要实现 retrieval 逻辑
- 不要实现前端逻辑

**输入**
- `chat_len_gt_1000_10_users.jsonl`
- 现有写入脚本
- 设计稿：`docs/superpowers/specs/2026-03-10-memory-eval-platform-design.md`
- 详细计划：`docs/superpowers/plans/2026-03-10-memory-ingestion-eval.md`

**输出**
至少应产出：
- `dataset_manifest.json`
- `conversation_splits.json`
- `write_runs/<experiment_unit>.json`
- 原始存储导出
- 对应测试文件

**禁止事项**
- 不要把 retrieval strategy 塞进写入 runner
- 不要直接给前端输出临时格式替代协议文件
- 不要把新的逻辑继续堆回单个大脚本而不抽边界

**完成判定**
1. 切分规则与设计一致
2. 8 个实验单元可枚举、可执行
3. 写入结果和原始存储均有标准化导出
4. 结果可供 retrieval 阶段直接消费

**Review 重点**
- 稳定 ID
- seed 记录
- split mode 正确
- adapter 是否隔离框架差异

---

## Template B: Memory Retrieval Eval

**任务标题**
实现统一的记忆检索评测执行器。

**背景**
仓库内已有 `test_mem0_retrieval.py`，但它只是手写 query 的单点验证脚本，不支持统一数据协议、多 strategy、8 个实验单元对比，也不输出可供前端使用的富结果。

本任务要在“入库评测”计划交付物基础上，完成完整 retrieval 层。

**目标**
基于协议化切分数据和写入产物，实现 3 个 retrieval strategy，并跑完 8 个实验单元的检索结果导出。

**你必须遵循的规则**
- retrieval 必须消费 `conversation_splits.json` 与 `write_runs/...`
- 必须实现 3 个 strategy：
  - `s1_raw_user_turn`
  - `s2_ctx_plus_query`
  - `s3_assistant_turn_probe`
- strategy 必须是独立对象，不允许写成一堆 if/else 分支
- 每条结果都必须显式包含：
  - `strategy_id`
  - `strategy_version`
  - `query_role`
  - `request_payload`
  - `response_items`
  - `timing_ms`
  - `error`
- 不要实现前端页面

**输入**
- `dataset_manifest.json`
- `conversation_splits.json`
- `write_runs/<experiment_unit>.json`
- 设计稿：`docs/superpowers/specs/2026-03-10-memory-eval-platform-design.md`
- 详细计划：`docs/superpowers/plans/2026-03-10-memory-retrieval-eval.md`

**输出**
至少应产出：
- `retrieval_runs/<strategy>/<experiment_unit>.json`
- 对应 schema
- 对应策略实现文件
- 对应测试文件

**禁止事项**
- 不要用手写 query 替代协议化 query
- 不要把 strategy 逻辑埋在 adapter 里
- 不要输出只有展示字段、没有 raw request/response 的结果

**完成判定**
1. 3 个 strategy 可独立运行
2. 8 个实验单元都可产出标准化 retrieval 结果
3. 失败态不会丢失，而是结构化记录
4. 结果可供前端和后续汇总直接消费

**Review 重点**
- strategy 是否独立
- query role 是否正确
- request/raw/normalized/error 是否分层
- assistant probe 是否按约束执行

---

## Template C: Memory Comparison Frontend

**任务标题**
实现记忆对照实验前端页面。

**背景**
前端页面的目标不是做通用后台，而是做“实验对照工作台”：
- 左侧看最近约 23 句 CTX
- 当前 query 高亮
- 明确区分 `user turn` / `assistant turn`
- 右侧对照 8 个实验单元
- 后续可以继续对齐风格，但当前第一目标是功能与信息架构正确

**目标**
构建一个只依赖 `ui_view_model.json` 的前端页面，支持 query、strategy、实验单元对照和调试抽屉。

**你必须遵循的规则**
- 前端不能直接访问 `mem0` 或 `EverMemOS`
- 前端只读 `ui_view_model.json`
- 必须支持 mock 数据启动
- 必须显式区分 `user turn` 与 `assistant turn`
- 重点是可对照、可读，不是花哨 dashboard

**输入**
- 设计稿：`docs/superpowers/specs/2026-03-10-memory-eval-platform-design.md`
- 详细计划：`docs/superpowers/plans/2026-03-10-memory-comparison-frontend.md`
- 后续会接 `ui_view_model.json`

**输出**
至少应产出：
- `web/` 前端工程
- 控制栏、CTX 面板、结果网格、实验卡片、调试抽屉
- mock view model
- 真实 `ui_view_model.json` 加载逻辑

**禁止事项**
- 不要直接耦合底层框架接口
- 不要把错误态、空结果隐藏掉
- 不要把 8 个实验单元平铺成没有阅读路径的一堆卡片

**完成判定**
1. mock 数据能完整展示页面
2. 真实 `ui_view_model.json` 能接入
3. 8 个实验单元可稳定对照
4. role、strategy、错误态都清晰可见

**Review 重点**
- 是否围绕“对照”组织信息
- role 区分是否一眼可见
- 空结果、部分结果、失败结果是否可理解
- 是否严格只依赖 `ui_view_model.json`

---

## Recommended Dispatch Order

1. 先发 Template A
2. Template B 等 Template A 的协议产物稳定后开工
3. Template C 可以先用 mock 数据并行开工，后续再接真实数据

## Recommended Review Order

1. 先 review A 的协议与切分结果
2. 再 review B 的 strategy 与 retrieval 输出
3. 最后 review C 的前端对照效果与真实数据接入
