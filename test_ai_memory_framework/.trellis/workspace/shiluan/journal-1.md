# Journal - shiluan (Part 1)

> AI development session journal
> Started: 2026-04-15

---



## Session 1: Streamlit Compare 页面搜索与导出优化

**Date**: 2026-04-16
**Task**: Streamlit Compare 页面搜索与导出优化
**Branch**: `master`

### Summary

优化 streamlit_compare_memory_servers.py：新增文件级与轮次级细粒度搜索，标注 resolved_actions 含义，增加可自定义导出部分的 LLM TXT 导出；更新 backend spec 中的 demo 约束，并在 AGENTS.md 中增加 post-task next-step prompt 规则。

### Main Changes

(Add details)

### Git Commits

| Hash | Message |
|------|---------|
| `103eb70` | (see git log) |
| `85433d1` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 2: 集成 anchor_memory 到 memory_simulator_v2

**Date**: 2026-04-17
**Task**: 集成 anchor_memory 到 memory_simulator_v2
**Branch**: `master`

### Summary

在 run_memory_simulator_v2.py 中集成 anchor_memory 显示：新增 --light-memory-config 参数自动推断 light_memory 服务的 base_url/llm_log/history_db/label；runner 在 memory/write 后立即读取 sqlite 的 memory_anchor_state 并写入 SimulationRoundResult.anchor_after；streamlit_memory_simulator.py 同步展示每轮 Anchor Memory。实际运行验证通过，error_count 从路径错误导致的 6 降至 1（偶发 llm_log 超时）。

### Main Changes

(Add details)

### Git Commits

| Hash | Message |
|------|---------|
| `0ab3d0a` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 3: 更新 code-spec：记录集成 anchor_memory 时的坑

**Date**: 2026-04-17
**Task**: 更新 code-spec：记录集成 anchor_memory 时的坑
**Branch**: `master`

### Summary

在 quality-guidelines.md 中记录两个常见错误：1) 硬编码外部服务路径导致 llm_log 超时；2) 在可能失败的后续操作之后才读取 API 副作用数据，导致异常时丢失关键状态。

### Main Changes

(Add details)

### Git Commits

| Hash | Message |
|------|---------|
| `e21ffe2` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 4: full-chain memory demo：ingest + FastAPI + 对比 UI

**Date**: 2026-04-20
**Task**: full-chain memory demo：ingest + FastAPI + 对比 UI
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

## 本次完成内容

| 模块 | 说明 |
|------|------|
| `mock_full_chat/ingest.py` | 并发入库脚本：hibae JSONL → light_memory /memory/write，window_size=20，ThreadPoolExecutor session 间并发，ingest_state.json 断点续跑 |
| `mock_full_chat/server.py` | FastAPI 后端：/api/sessions、/api/retrieve（即时检索）、/api/chat/fetch（并行双路 LLM 对比），上下文窗口截断，prompt_config.json 自动填充模板变量 |
| `mock_full_chat/static/index.html` | 三列对比 UI（1:1:4 CSS Grid），点击消息立即检索记忆，Fetch 并排展示有/无记忆回复 |
| `mock_full_chat/prompt_config.json` | 每个 user_id 的 profile 字段（personality、backstory、relationship 等），与已入库 session 全部对齐 |
| `docs/plans/` | 设计文档 |

---

## 复盘：被指出的问题及根本原因

### 1. 设计阶段没有主动确认业务参数
**现象**：`retrieve_type` 初版设为 `"all"`，导致检索极慢；Bot name / User name 设计成全局手动输入，而非随 session 自动绑定；Context window 设计成自由输入框，而非有意义的两档选择。
**根本原因**：这三个问题都出在设计阶段——在 brainstorm / plan 环节没有主动向用户确认关键业务参数：
- 这个场景用哪种记忆类型？（fact / timeline / all）
- 机器人名称和用户名称是全局配置还是 session 绑定的？
- 上下文窗口有没有业务意义上的常用值？

AI 在不确定时倾向于选"最全"或"最通用"的默认值（all、自由输入），但这往往不是用户实际需要的。**凡是涉及业务参数选择的地方，设计阶段必须明确问出来，不能靠猜测兜底。**

### 2. 没有在实现前读项目的编码规范
**现象**：ingest.py 初版是单线程顺序写入，tqdm 使用方式也不符合项目约定。
**根本原因**：在写代码之前没有认真执行 `trellis:before-dev` 步骤，仅扫了一眼 index 就开始实现。项目的 logging-guidelines.md 中有清晰的模式示例（`ThreadPoolExecutor + as_completed`，tqdm 在外层统一更新），这些是项目积累的约定，不读就会写出不一致的代码。**before-dev 不是走流程，是真正要读完再动手。**

### 3. 前后端联调时应主动加后端日志
**正向经验**：用户主动要求在 retrieve 接口加日志后，联调效率明显提升——能直接从终端看到请求 query、返回 hits 数、耗时，不用再靠前端猜。
**应形成习惯**：凡是新写的前后端接口，尤其是涉及外部服务调用（memory API、LLM API）的关键路径，主动加上入参摘要 + 耗时 + 返回结果摘要的日志，不需要用户提醒。这是联调效率的基本保障。


### Git Commits

| Hash | Message |
|------|---------|
| `674ccdd` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 5: 批量检索脚本 + 规范化批量脚本约定

**Date**: 2026-04-22
**Task**: 批量检索脚本 + 规范化批量脚本约定
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

## 本次完成内容

| 模块 | 说明 |
|------|------|
| `mock_full_chat/batch_retrieve.py` | 批量检索脚本：10个session × 所有user消息cursor全量跑检索，结果写入 batch_retrieve_results.jsonl |
| `.trellis/spec/backend/quality-guidelines.md` | 新增两条 Required Patterns：`--workers`/`--max-size` 标准参数约定 + tqdm 进度条约定 |
| `.claude/commands/trellis/finish-work.md` | 末尾加 Final Step：commit 后自动触发 record-session |
| `.gitignore` | 新增 `*results*.jsonl` 忽略规则 |

## 设计要点

- batch_retrieve.py 每条结果含 `context_window`（cursor 前后各5条对话），供后续 Explore agent 分析哪些检索点有强记忆关联
- 支持 `--resume` 断点续跑、`--max-size` 限制 session 数、`--modes` 多模式并跑
- 进度条用 tqdm（含 ETA + errors postfix）

## 后续待做

- 用 Explore agent 分析 batch_retrieve_results.jsonl，找出哪些检索点类似 test_memory_follow.py（对话上下文明确关联强记忆点），用于后续批量测试

## 规范变更

- 所有批量脚本必须带 `--workers`（并发数）和 `--max-size`（顶层单元限制）两个参数
- 进度条统一用 tqdm，禁止手写 print 进度
- finish-work 完成后自动触发 record-session（不需要手动调用）


### Git Commits

| Hash | Message |
|------|---------|
| `40220d3` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 6: prompts_debug.py 双模式 CLI 工具

**Date**: 2026-04-22
**Task**: prompts_debug.py 双模式 CLI 工具
**Branch**: `master`

### Summary

为 mock_full_chat/prompts_debug.py 添加两个子命令：preview（随机抽样 N 条组装 prompt 写到 /tmp/prompt_debug.txt）和 batch（并发调 LLM 批量评估，输出 batch_eval_{model}_{PROMPT_VERSION}.jsonl）。支持 --model 覆盖模型、--workers、--max-size、--resume 标准批量参数，tqdm 进度条，collect-and-continue 错误处理。新增设计文档 docs/plans/2026-04-22-prompts-debug-design.md。

### Main Changes

(Add details)

### Git Commits

| Hash | Message |
|------|---------|
| `0070d7a` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 7: memory follow 对比实验脚本

**Date**: 2026-04-22
**Task**: memory follow 对比实验脚本
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

| 文件 | 变更 |
|------|------|
| `mock_full_chat/prompts_debug.py` | `_record_key_fields` 补存 `context_window`（完整消息列表） |
| `mock_full_chat/memory_follow.py` | 新脚本：`run`/`export` 两步流程 |

**新增功能**：
- `run` 子命令：读取 `batch_eval_*.jsonl`，筛选 `contain_related_memory=True` 记录，批量生成有记忆/无记忆回复；支持 `--render`、`--n`、`--workers`、`--max-size`、`--resume`
- `export` 子命令：将 run 结果导出为 txt 报告；支持 `--with-history`、`--max-size`
- 兼容 llm_response 中 ` ```json``` ` 包裹格式（Gemini 返回 markdown fenced block 导致解析失败的 bug 修复）
- 开跑前打印解析摘要（total/group_error/llm_parse_error/relevant/not_relevant）

**Key fix**: `context_window` 未被保存导致 memory follow 脚本无法取得对话历史，补存后需重新跑 `prompts_debug.py batch`


### Git Commits

| Hash | Message |
|------|---------|
| `d37cf39` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 8: Follow 结果评审 UI + pipeline 统一入口

**Date**: 2026-04-23
**Task**: Follow 结果评审 UI + pipeline 统一入口
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

| 模块 | 变更 |
|------|------|
| `server.py` | 新增 3 个 `/api/memory-follow/*` 接口（runs/records/export）|
| `static/index.html` | 新增「Follow 结果」tab：session 角标、消息高亮、对比面板、导出 |
| `pipeline.py` | 新建：retrieve / eval / follow 三阶段统一 CLI 入口 |
| `batch_retrieve.py` | 逻辑抽到 `run()` 函数；`--resume` 默认开启改为 `--no-resume` 关闭 |
| `memory_follow.py` | `build_export_text()` 抽为公共函数；同步 `--no-resume` |
| `prompts_debug.py` | `--resume` 同步改为默认开启 |

**Follow 结果 UI 功能**：
- Session 列：有 follow 结果的 session 显示「N 可 review」绿色角标
- 消息列：有结果的 user 消息整行绿色底色高亮
- Col 3：可折叠 Memory Block + 左右两列 n 条回复对比（无记忆 vs 有记忆）
- 导出工具栏：cursor 范围（手动/全部/已加载范围）+ 含对话历史选项 → 浏览器直接下载 txt

**pipeline 统一入口**：
```
python pipeline.py retrieve
python pipeline.py eval batch
python pipeline.py follow run --input batch_eval_xxx.jsonl --render v0
python pipeline.py follow export --input memory_follow_run_xxx.jsonl
```

**pipeline 状态诊断**：10 sessions 全部 ingested；retrieve 全覆盖；eval batch 只跑了前 3 sessions（--max-size 10），需补跑剩余 7 个 session。


### Git Commits

| Hash | Message |
|------|---------|
| `c840cec` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 9: 更新 code-spec：三条新规范

**Date**: 2026-04-23
**Task**: 更新 code-spec：三条新规范
**Branch**: `master`

### Summary

记录本轮开发中发现的三条规范：--no-resume 模式（resume 默认开启）、LLM JSON 被 markdown 代码块包裹的 Gemini 坑、批处理脚本暴露 run() 函数供 pipeline 调用

### Main Changes

(Add details)

### Git Commits

| Hash | Message |
|------|---------|
| `9f5c7fa` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 10: chaiting 格式适配 + ignore 过滤 + pipeline 修复

**Date**: 2026-04-23
**Task**: chaiting 格式适配 + ignore 过滤 + pipeline 修复
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

## chaiting 格式全链路适配
- `ingest.py`: --format auto|hibae|chaiting + 三种 system_prompt 格式的 bot_prompt 提取 + content_type=4 解析 + session_key 含 bot_id + product=flipped + --rebuild-msg-index 消息缓存
- `batch_retrieve.py`: load_normalized_messages 适配 chaiting
- `server.py`: _load_raw_messages 适配 chaiting + msg_cache 优先

## ignore_testcases.txt 全局过滤
- prompts_debug / memory_follow 自动跳过 ignore session
- server.py 新增 /api/ignore-list 接口
- 前端全局 toggle「🚫 屏蔽过滤用例」

## Bug 修复（6 个）
1. cursor 1-based index 当作位置索引 → 改为按字段查找
2. context_window 含未来消息 → 去掉 ctx_after
3. resume 只查第一条 → 改查组内所有记录
4. follow run 只用 5 条历史 → 从 msg_cache 读 20 条
5. --no-resume append 产生重复 → 先清空旧文件
6. export 和 web 显示不一致 → export API 加 query_mode 过滤 + 去重

## Spec 更新（10 条新规范）
- chaiting 数据解析 5 条（字段名≠语义、先搜已有实现、不盲目接受 fallback、先采样分布、content_type 不能跳过）
- pipeline 架构 5 条（中间文件不存大字段、1-based index 问题、cursor 包含约定、export 过滤一致性、resume 全记录检查）
- --no-resume + append 重复记录 1 条

## 其他
- `mock_full_chat/README.md` 完整命令速查


### Git Commits

| Hash | Message |
|------|---------|
| `19117eb` | (see git log) |
| `e69cd4b` | (see git log) |
| `39b0321` | (see git log) |
| `c9d1714` | (see git log) |
| `27c14a7` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete
