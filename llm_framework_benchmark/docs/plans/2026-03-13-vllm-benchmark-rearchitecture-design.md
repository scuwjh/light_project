# vLLM Benchmark System Rearchitecture Design

## 背景

当前仓库中的 vLLM 基准测试代码，更偏向“参数扫测脚本集合”：

- Python 脚本同时承担了 server 生命周期管理、请求调度、结果采集、结果汇总等多种职责
- `prod_json` 已经被当作可直接消费的请求数据使用，但缺少清晰的中间数据契约
- 调度逻辑与请求执行逻辑耦合较深，不利于复现、替换和扩展
- 分析脚本与结果格式存在演进遗留，长期维护成本较高

本次重构目标不是继续兼容旧脚本体系，而是围绕“流量投放可复现、可灵活调整、职责清晰隔离”重新设计一套新的执行链路。

## 目标

本次重构以 vLLM 为优先落地方向，但接口设计上为后续接入 TensorRT-LLM 预留扩展空间。

核心目标：

- 将 `流量回放/调度`、`请求执行/采集`、`结果分析` 清晰解耦
- 统一以 `plan` 作为执行输入，保证复现性
- 将 `vllm serve` 的启动/停止与 engine 参数扫测外移到 Shell 层
- Python 执行器只面对“已经 ready 的 server”
- 请求级结果落盘，支持后续按请求顺序、分组、标签、profile 做分析

明确不做的事情：

- 不兼容现有 Python benchmark 脚本形态
- 不在 Python 执行器内部管理 server 生命周期
- 不在本阶段引入缓存预热策略建模
- 不在 `plan` 中绑定 vLLM engine 启动参数

## 设计原则

- KISS：执行链路围绕单一输入 `plan` 展开，不在执行器内部推导额外调度规则
- YAGNI：本阶段只支持 `timeline` 和 `fixed_concurrency` 两种模式
- DRY：请求参数模板集中放在 `plan.json` 的 `request_profiles` 中，避免逐请求重复
- 单一职责：
  - Shell 只负责 server 编排
  - Prepare 只负责产出 plan
  - Executor 只负责执行与采集
  - Analyzer 只负责消费结果做分析

## 总体架构

重构后的链路如下：

1. 原始业务数据输入到 Prepare 层
2. Prepare 层输出一个可直接执行的 `plan`
3. Shell 启动带指定 engine 参数的 `vllm serve`
4. Python 执行器读取 `plan`，向一个已就绪的 server 发请求并采集结果
5. Python 分析器读取请求级结果和 run 元数据，输出聚合分析

职责拆分如下：

- `prepare`
  - 输入原始业务数据和调度规则
  - 输出可执行 `plan`
- `shell orchestration`
  - 启停 `vllm serve`
  - 注入 engine 参数
  - 做参数矩阵扫测
- `executor`
  - 读取 `plan`
  - 查询 `/v1/models`
  - 按计划投送请求
  - 记录请求级结果
- `analyzer`
  - 消费 run 元信息和请求级结果
  - 输出 summary、对比、切片分析

## Plan 数据契约

`plan` 是唯一执行输入，但拆分为两个文件：

- `plan.json`
- `requests.jsonl`

### plan.json

`plan.json` 保存本次实验的小体量静态信息和请求参数模板，不包含模型名，也不包含 server engine 参数。

建议字段：

- `plan_id`
- `plan_version`
- `dataset_id`
- `created_at`
- `mode`
- `request_profiles`

其中：

- `mode` 仅支持：
  - `timeline`
  - `fixed_concurrency`
- `request_profiles` 为 JSON 对象，按 `profile_id` 组织请求模板

`request_profiles` 中的字段参考现有请求 payload，保留：

- `max_tokens`
- `temperature`
- `top_p`
- `top_k`
- `min_p`
- `repetition_penalty`
- `stop`
- `stream`
- `skip_special_tokens`

设计约束：

- 不包含 `model`
  - 执行时以 server 的 `/v1/models` 实际返回为准
- 不包含 `server_config`
  - `tensor_parallel_size`、`max_model_len`、`enable_prefix_caching` 等由 Shell 管理

### requests.jsonl

`requests.jsonl` 保存逐条请求计划，支持流式读取，避免大文件一次性读入内存。

建议字段：

- `request_id`
- `profile_id`
- `data_id`
- `prompt` 或 `prompt_ref`
- `scheduled_at`
- 可选 `group_id`
- 可选 `slot_id`
- 可选 `tags`

设计约束：

- 逐条请求不重复携带完整采样参数
- 通过 `profile_id` 关联 `plan.json` 中的 `request_profiles`
- `scheduled_at` 为统一执行时间基准字段
- 两种模式都统一落为 plan，而不是让执行器二次生成调度逻辑

## Prepare 层职责

Prepare 层负责把“原始业务数据 + 流量规则”编译为 `plan`。

其输出不是一般意义上的“标准化样本集”，而是“可直接执行的请求计划”。这样做的理由：

- 复现性更强，执行器不需要再次推导调度顺序
- 流量形状作为实验定义的一部分被显式保存
- 后续可以快速定位结论变化究竟来自数据变化还是调度变化

Prepare 层职责包括：

- 将原始业务数据映射为 `data_id`
- 为每条请求分配 `profile_id`
- 生成 `scheduled_at`
- 输出 `plan.json`
- 输出 `requests.jsonl`

本阶段不强制定义更细粒度的 prepare 内部实现，只要求最终 plan 契约稳定。

## 执行器设计

Python 执行器只负责对“已就绪的 server”发请求和采集结果，不负责管理 server 进程。

执行器输入：

- `server_base_url`
- `plan_dir`
- 运行输出目录

执行器启动后流程：

1. 读取 `plan.json`
2. 流式读取 `requests.jsonl`
3. 查询 `/v1/models`
4. 写入本次 `run` 元数据
5. 按 `mode` 执行请求
6. 逐条落盘请求级结果
7. 生成聚合 summary

执行器内部逻辑拆分为：

- `PlanReader`
  - 加载 `plan.json`
  - 校验 `request_profiles`
  - 流式读取 `requests.jsonl`
- `Dispatcher`
  - `timeline`：按 `scheduled_at` 发请求
  - `fixed_concurrency`：按请求顺序维护固定并发窗口
- `Collector`
  - 记录请求级结果
  - 输出 summary 所需统计

## Shell 编排层设计

Shell 层负责实验编排和 `vllm serve` 生命周期管理。

职责包括：

- 用不同 engine 参数启动 `vllm serve`
- 等待 `/health` ready
- 调用执行器运行某个 `plan`
- 回收服务并进入下一组参数

Shell 层只处理：

- server 启停
- engine 参数矩阵
- run 批量编排

Shell 不处理：

- prompt 内容
- 请求参数模板
- 请求级调度
- 请求级结果聚合

这样参数扫测会比当前把一切塞进 Python benchmark 脚本更清晰。

## 结果产物设计

一次实验运行生成一个独立 `run_dir`，至少包含：

- `run.json`
- `results.jsonl`
- `summary.json`
- 可选 `errors.jsonl`

### run.json

保存运行级元信息：

- `run_id`
- `plan_id`
- `plan_version`
- `dataset_id`
- `started_at`
- `finished_at`
- `server_base_url`
- `/v1/models` 实际返回的模型信息
- `mode`
- 输出文件路径
- 可选实验标签

### results.jsonl

请求级结果一行一条，建议字段：

- `request_id`
- `data_id`
- `profile_id`
- `scheduled_at`
- `sent_at`
- `finished_at`
- `latency`
- `ttft`
- `status_code`
- `success`
- `error_type`
- `error_message`
- `prompt_tokens`
- `completion_tokens`
- 必要的响应摘要或 `response_ref`

设计取舍：

- 不直接保存完整 prompt 主体作为主结果内容
- 通过 `data_id` 关联原始数据
- 如需防止数据漂移，可在后续扩展 `prompt_hash`

### summary.json

保存常用聚合指标：

- 总请求数
- 成功数
- 失败数
- avg/p50/p90/p99 latency
- avg/p50/p90/p99 ttft
- request throughput
- token throughput
- 分 profile / 分 tag 的聚合结果

## 分析器设计

分析器只消费结果文件，不依赖执行器内部实现。

输入：

- `run.json`
- `results.jsonl`

输出：

- 运行级聚合 summary
- profile 对比
- tag 对比
- 错误分析
- 请求顺序切片分析

这样做的意义是：

- Prepare 可替换
- 调度模式可替换
- server 参数可替换
- 只要结果 schema 不变，分析层就可以持续复用

## 最小完整测试闭环

为了避免一上来做成“大而全系统”，本次重构需要先定义一个最小但完整可跑通的闭环。这个闭环的目标不是覆盖所有能力，而是验证新架构的主链路已经成立：

`prod_json -> prepare -> plan -> shell 启动 vllm serve -> executor -> run artifacts -> analyzer`

本次最小闭环固定使用：

- 数据源目录：`prod_json`
- 最小输入文件：`prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101`
- 样本规模：`256`
- 模型路径：`/data3/public/models/fsft.f2k.chaiapi_pref_v1.3.1.e1.dpo.pref.s180.v1.3.1.e1.pk32_175.s12.8.r3.r32.e1`
- 推理框架：vLLM

推荐的最小闭环范围：

- 只做一个最小 plan
- 只跑一个最小 server profile
- 只执行一次完整 run
- 只输出一份最小分析结果

为控制复杂度，最小闭环建议：

- 先从 `prod_json` 里取一个小规模子集
- 只生成一个 `plan_id`
- 只使用一个 `request_profile`
- 两种调度模式都要覆盖，但实现顺序先并发、后时间线

推荐优先验证顺序：

1. `fixed_concurrency`
2. `timeline`

理由：

- `fixed_concurrency` 更容易快速验证 plan、执行器和结果落盘链路
- `timeline` 在此基础上只增加按时序投送能力，适合作为第二步扩展

最小闭环的验收标准：

- Prepare 能稳定产出 `plan.json + requests.jsonl`
- Shell 能稳定启动模型并确认 `/health`、`/v1/models`
- Executor 能按 plan 发请求并生成 `run.json + results.jsonl + summary.json`
- Analyzer 能消费结果并输出最小分析文件
- 最小测试与实跑闭环都需要覆盖
- 全链路中每个阶段的输入输出都可被单独检查

最小闭环的默认执行参数：

- `fixed_concurrency` 并发数：`16`
- `timeline` 第一版投放规则：每 `1000ms` 并发发送 `10` 个请求
- 请求选择规则：按源文件顺序取前 `256` 条
- 原始记录映射规则：`1 条原始 JSONL 记录 -> 1 条请求`
- 请求正文来源：取该记录最终用于请求的 `chatml_prompt`
- 请求采样参数：沿用现有脚本默认 payload
- 请求超时：`600s`
- 重试次数：`0`
- server 启动命令第一版参考：

```bash
python -m vllm.entrypoints.openai.api_server \
  --model "$MODEL_PATH" \
  --host 0.0.0.0 \
  --port 9090 \
  --max-model-len 8192 \
  --pipeline-parallel-size 2 \
  --quantization fp8
```

- `conda` 环境命名规则：`vllm_<version>`

## 分阶段确认点

后续实施时，每完成一个阶段，都需要把产出的文件和关键执行结果与用户确认后再进入下一步。建议确认点如下。

### 阶段 1：Prepare

目标：

- 从 `prod_json` 读取一小批数据
- 生成最小可执行 plan

需要展示给用户确认的内容：

- `plan_dir` 路径
- `plan.json`
- `requests.jsonl` 前若干行样例
- 请求数统计
- `profile_id` 与请求参数模板内容

阶段输出：

- `plan.json`
- `requests.jsonl`
- 输入目录产物

### 阶段 2：Shell 启动 server

目标：

- 使用指定模型路径启动 `vllm serve`
- 确认服务已经 ready

需要展示给用户确认的内容：

- Shell 脚本路径
- 实际启动命令
- server 日志文件路径
- `/health` 成功结果
- `/v1/models` 返回结果

阶段输出：

- server 启动脚本
- server 日志
- 健康检查结果
- model 列表返回结果

### 阶段 3：Executor 执行 plan

目标：

- 对已启动 server 执行最小 plan
- 落请求级结果

需要展示给用户确认的内容：

- 执行命令
- `run_dir` 路径
- `run.json`
- `results.jsonl` 前若干行样例
- `summary.json`
- 请求总数、成功数、失败数

阶段输出：

- `run.json`
- `results.jsonl`
- `summary.json`
- 可选 `errors.jsonl`

### 阶段 4：Analyzer 最小分析

目标：

- 基于单次 run 输出最小分析结果

需要展示给用户确认的内容：

- 分析命令
- 分析输出目录
- 最小分析文件内容
- 核心聚合指标摘要

阶段输出：

- 最小分析结果文件

## 最小闭环落地策略

最小闭环实现时，应优先验证“系统链路成立”，而不是追求一次支持所有能力。推荐按以下策略推进：

- 第一步只支持一个 `request_profile`
- 第一步只支持 `fixed_concurrency`
- 第一步只做单 run
- 第一步先不引入额外切片分析
- 第一步同时补最小测试与一次真实闭环运行

等最小闭环稳定后，再扩展：

- 多 profile
- `timeline` 模式
- 多 run 对比分析
- Shell 参数矩阵扫测

这样能保证每一步都可验证、可回滚、可解释。

## 目录约定

输入与输出目录分离。

建议目录结构：

- 输入目录：
  - `inputs/plans/<plan_id>/plan.json`
  - `inputs/plans/<plan_id>/requests.jsonl`
- 输出目录：
  - `outputs/run_id_<run_id>/run.json`
  - `outputs/run_id_<run_id>/results.jsonl`
  - `outputs/run_id_<run_id>/summary.json`
  - `outputs/run_id_<run_id>/errors.jsonl`
  - `outputs/run_id_<run_id>/analysis/...`

这样可以避免输入 plan 与运行产物混放，便于复跑与归档。

## 扩展边界

本设计优先服务 vLLM，但为后续 TensorRT-LLM 预留边界：

- `plan` 不绑定具体推理框架
- `request_profiles` 只描述 OpenAI-compatible 请求级参数
- `executor` 与 `server_config` 解耦

后续若接 TensorRT-LLM，可新增：

- TensorRT-LLM 专用 Shell 编排器
- TensorRT-LLM 执行器适配层

无需推翻 `prepare -> plan -> results -> analysis` 主链路。

## 迁移建议

建议采用分阶段迁移：

1. 新建 `plan` 契约和目录结构
2. 先实现新的 vLLM Python 执行器
3. 用 Shell 接管 `vllm serve` 启停和参数扫测
4. 新建基于 `results.jsonl` 的分析器
5. 旧脚本逐步废弃，不做兼容适配

这样可以降低一次性推翻全部逻辑的风险。

## 待实现清单

- 定义 `plan.json` 与 `requests.jsonl` 的正式 schema
- 实现 plan 校验器
- 实现 vLLM Python 执行器
- 实现请求级结果写入器
- 实现基于 `results.jsonl` 的分析器
- 编写 Shell 实验编排脚本
- 为 TensorRT-LLM 预留接口命名与目录布局

## 结论

本次重构的核心不是“重写 benchmark 脚本”，而是将系统重心从“参数扫测脚本集合”切换为“基于 plan 的流量实验系统”。

新的职责边界如下：

- Prepare：产出 plan
- Shell：管理 server 和参数扫测
- Executor：执行 plan 并采集请求级结果
- Analyzer：消费结果做分析

这是当前目标下最直接、最可复现、也最便于后续扩展的方案。
