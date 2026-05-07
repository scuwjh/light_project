# Task: 在 memory_simulator_v2 中集成 anchor_memory 显示

## 目标
在 `run_memory_simulator_v2.py` 的运行结果和对应 demo (`streamlit_memory_simulator.py`) 中，集成展示 `anchor_memory`。

## 范围
- **只做集成显示**，不调试 anchor_memory 本身的 prompt 或参数。
- 利用 `light_memory` 服务已生成的 `anchor_memory`（存储在 sqlite `memory_anchor_state` 表中）。

## 方案
1. `run_memory_simulator_v2.py` 新增 `--light-memory-config` 参数，从 toml 自动推断 `memory_api_base_url`、`llm_log_file`、`history_db_path`、`memory_api_label`。保留显式参数用于覆盖。
2. `src/memory_simulator/schema.py` 的 `SimulationRoundResult` 新增 `anchor_after` 字段。
3. `src/memory_simulator/runner.py`：
   - 增加 `read_memory_anchor_state` 函数（从 sqlite 读取）。
   - 在 `run_memory_api_simulation_case` 每次 `memory/write` 后立即读取当前 session 的 anchor 状态（不依赖 llm_log）。
   - 将 `anchor_after` 写入 `SimulationRoundResult`。
4. `streamlit_memory_simulator.py` 在 `_render_round_card` 中展示 `anchor_after` 内容。

## 验收标准
- [x] `run_memory_simulator_v2.py run --light-memory-config <toml>` 成功执行。
- [x] 生成的 results JSONL 中每行包含 `anchor_after` 字段（包括 llm_log 超时的 round）。
- [x] `streamlit_memory_simulator.py` 的 round 卡片中能看到 `anchor_after` 的 `anchor_content`。
- [x] 不传入 `--light-memory-config` 时行为与之前一致（`anchor_after` 为 null）。
