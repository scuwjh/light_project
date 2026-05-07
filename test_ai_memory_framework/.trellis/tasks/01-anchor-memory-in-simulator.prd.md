# PRD: anchor_memory 集成到 memory_simulator_v2

## 背景
`run_memory_simulator_v2.py` 用于调试 fact 提取和 update 合并 prompt。`light_memory` 服务已支持 `anchor_memory` 并在 sqlite 中维护 `memory_anchor_state` 表，但 simulator 结果中尚未包含该字段，导致 demo 无法查看每轮 fact 提取时实际使用的 anchor 片段。

## 需求
将 `anchor_memory` 的当前状态（`anchor_after`）嵌入到 simulator 的每轮结果中，并在 `streamlit_memory_simulator.py` 中展示。

## 技术方案

### 1. 数据层
**文件**: `src/memory_simulator/schema.py`
- `SimulationRoundResult` 新增字段: `anchor_after: dict[str, Any] | None = None`

### 2. 采集层
**文件**: `src/memory_simulator/runner.py`
- 新增函数 `read_memory_anchor_state(history_db_path, user_id, assistant_id, group_id) -> dict | None`
- `run_memory_api_simulation_cases` 签名新增 `history_db_path: Path | None = None`
- `run_memory_api_simulation_case` 签名新增 `history_db_path: Path | None = None`
- 在 `memory/write` 调用成功后，读取 `memory_anchor_state` 表，将结果赋值给 `anchor_after`
- 构造 `SimulationRoundResult` 时传入 `anchor_after`

### 3. CLI 层
**文件**: `run_memory_simulator_v2.py`
- 新增参数 `--light-memory-config`，指向 `light_memory` 的 toml 配置文件
- 从 toml 中自动推断：
  - `server.host` + `server.port` → `memory_api_base_url`
  - `mem0.history_db_path` → `history_db_path`
  - `mem0.llm.config.request_response_log_path` → `llm_log_file`
  - `runtime.runtime_key` → `memory_api_label`
- 保留 `--memory-api-base-url`、`--memory-api-label`、`--llm-log-file`、`--history-db-path` 作为显式覆盖项
- 将推导/显式参数传递给 `run_memory_api_simulation_cases`

### 4. 展示层
**文件**: `streamlit_memory_simulator.py`
- 在 `_render_round_card` 中增加 `anchor_after` 展示区域
- 展示 `anchor_content` 文本，若不存在则显示提示信息

## 兼容性
- `history_db_path` 为 `None` 时，`anchor_after` 为 `None`，不影响现有逻辑。
- 断点续跑（resume）逻辑无需修改，因为 `anchor_after` 会随新结果写入。

## 测试计划
1. 本地启动 `light_memory` 服务（已启动）。
2. 运行 `python run_memory_simulator_v2.py run --history-db-path /data/shi/online/release/light_memory/data/history.prompt_debug3.db --memory-api-base-url http://127.0.0.1:8047 --max-size 1`
3. 检查输出 JSONL 中是否包含 `anchor_after`。
4. 启动 `streamlit_memory_simulator.py`，验证页面正常展示 `anchor_after`。
