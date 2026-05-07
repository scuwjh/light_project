# 先准备 Poetry 虚拟环境

```bash
poetry install
```

# 一、启动 mem0

## 1. 先起依赖数据库

```bash
docker compose -f "mem0_server/docker-compose-db.yaml" up -d
```

## 2. 再起 mem0 HTTP 服务

```bash
poetry run bash "scripts/services/start_mem0_server.sh" \
  --daemon \
  --port 18000 \
  --log-file "logs/services/mem0_current.log"
```

## 说明

- 当前 benchmark 结构下，推荐用 mem0_server/docker-compose-db.yaml
- 不推荐用 mem0_server/docker-compose.yaml
- 因为 docker-compose.yaml 会连 mem0 服务容器一起起，和 scripts/services/start_mem0_server.sh 重复
- `start_mem0_server.sh` 现在会默认处理这几件事：
  - 自动 `unset PYTHONASYNCIODEBUG`
  - 默认导出 `MEM0_TELEMETRY=False`，避免官方 telemetry/Posthog 带来的额外后台线程增长
  - 默认把 `HISTORY_DB_PATH` 收口到仓库内 `mem0_server/history/history.db`
- `mem0` 的 embedding 现在默认不再走硅基流动，而是走阿里云 DashScope：
  - API Key: `DASHSCOPE_API_KEY`
  - 默认模型: `text-embedding-v4`
  - 默认接口: `https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding`
  - 默认维度: `1024`
- 所以正常情况下，直接用这个脚本起服务即可，不需要手动再补这几个环境变量
- 当前 benchmark 的 `mem0` adapter 会在正式写入前先调用 `/configure`，并下发一份“只保留 pgvector / LLM / embedder / reranker”的运行配置
- 现在 `mem0_server/main.py` 的默认配置已经去掉 `graph_store`
- 所以即使服务端在还没 `/configure` 时短暂回退到默认配置，也不会再因为缺少 `langchain_neo4j` 直接报错

# 二、启动 EverMemOS

## 1. 先起依赖

```bash
docker compose \
  -f "EverMemOS/docker-compose.yaml" \
  -f "run/evermemos.deps.override.yaml" \
  up -d mongodb elasticsearch milvus-etcd milvus-minio milvus-standalone
```

## 2. 再起 EverMemOS HTTP 服务

```bash
poetry run bash "scripts/services/start_evermemos.sh" \
  --daemon \
  --port 1995 \
  --log-file "logs/services/evermemos_current.log"
```

## 说明

- run/evermemos.deps.override.yaml 已经把 MinIO 宿主机端口改到 19000/19001
- 启动脚本 scripts/services/start_evermemos.sh 现在会把：
    - METRICS_PORT 默认收敛到 19090
    - TMPDIR 收敛到仓库内 run/tmp/evermemos
- 你直接执行上面这条启动命令即可

# 三、启动 MemU

## 1. 先起依赖容器

```bash
poetry run bash "scripts/services/start_memu_deps.sh" up
```

## 2. 再起 MemU HTTP 服务和 Temporal worker

```bash
HTTP_PROXY="http://127.0.0.1:7890" \
HTTPS_PROXY="http://127.0.0.1:7890" \
ALL_PROXY="http://127.0.0.1:7890" \
poetry run bash "scripts/services/start_memu_server.sh" \
  --daemon \
  --port 18100 \
  --api-log-file "logs/services/memu_api_current.log" \
  --worker-log-file "logs/services/memu_worker_current.log"
```

## 说明

- `start_memu_deps.sh` 只负责 PostgreSQL / Temporal / Temporal UI
- `start_memu_server.sh` 会同时拉起 API 和 worker
- 两个脚本都会优先读取仓库根目录 `.env`
- `start_memu_server.sh` 也会继承标准代理环境变量：
  - `HTTP_PROXY`
  - `HTTPS_PROXY`
  - `ALL_PROXY`
- 如果本机直接下载 Python 3.13 / `memu-py` 很慢，建议像上面那样显式带上 `7890` 代理
- 首次启动 MemU 时会自动执行一次 `uv sync --frozen --no-dev`
- 首次 `uv sync` 会做两件事：
  - 下载 Python 3.13 运行时
  - 本地编译 `memu-py==1.2.0` 的 Rust 扩展
- 这一步明显比后续启动慢，完成一次后，后面重启就会快很多
- 默认端口建议：
  - API: `18100`
  - PostgreSQL: `18432`
  - Temporal gRPC: `17233`
  - Temporal UI: `18088`
- 当前 benchmark 已按 `MemU` 的后台任务模型做了适配：
  - 写入时会自动分批提交 `/memorize`
  - 然后轮询 task 状态直到完成
  - 超时前会补做一次最终状态确认
- 全量跑数时，建议先显式设置：
  - `export MEMU_MESSAGE_BATCH_SIZE=20`
  - `export MEMU_TASK_TIMEOUT_SEC=300`
  - `export MEMU_TASK_TIMEOUT_PER_MESSAGE_SEC=5`
  - `export MEMU_POLL_INTERVAL_SEC=1`
- 当前不建议把 `MemU` 的 `--max-workers` 拉高，推荐 `1`

## 3. 启动完成后的快速健康检查

```bash
curl "http://localhost:18100/"
curl "http://localhost:18088/" >/dev/null && echo "temporal_ui_ok"
```

## 4. 常用日志位置

- `logs/services/memu_api_current.log`
- `logs/services/memu_worker_current.log`

# 四、启动 MemOS

## 1. 先起依赖容器

```bash
poetry run bash "scripts/services/start_memos_deps.sh" up
```

## 2. 再起 MemOS HTTP 服务

```bash
HTTP_PROXY="http://127.0.0.1:7890" \
HTTPS_PROXY="http://127.0.0.1:7890" \
ALL_PROXY="http://127.0.0.1:7890" \
poetry run bash "scripts/services/start_memos_server.sh" \
  --daemon \
  --port 18001 \
  --log-file "logs/services/memos_current.log"
```

## 说明

- `start_memos_deps.sh` 负责 Neo4j + Qdrant
- `start_memos_server.sh` 首次会在 `run/.venv_memos` 安装 `MemoryOS`
- 当前默认把 MemOS reranker 收敛到 `cosine_local`，优先保证最小联调稳定
- 当前 benchmark 已按 `MemOS` 的服务模型做了适配：
  - 写入时会自动分批调用 `/product/add`
  - 默认走 `async` 模式
  - 每批写入后会调用 `/product/scheduler/wait` 等待当前用户落稳
- 全量跑数时，建议先显式设置：
  - `export MEMOS_MESSAGE_BATCH_SIZE=20`
  - `export MEMOS_WAIT_TIMEOUT_SEC=300`
  - `export MEMOS_POLL_INTERVAL_SEC=1`
- 当前不建议把 `MemOS` 的 `--max-workers` 拉高，推荐 `1`
- 默认端口：
  - API: `18001`
  - Neo4j HTTP: `17474`
  - Neo4j Bolt: `17687`
  - Qdrant HTTP: `16333`
  - Qdrant gRPC: `16334`

# 五、启动 Zep Community Edition

```bash
poetry run bash "scripts/services/start_zep_ce.sh" up
```

## 说明

- 这条命令会一起拉起 `Zep API + Postgres(pgvector) + Graphiti + Neo4j`
- 默认端口：
  - API: `18002`
  - Graphiti: `18003`
  - Postgres: `15432`
  - Neo4j HTTP: `17475`
  - Neo4j Bolt: `17688`

# 六、准备全量 benchmark 输入

假设输入文件就是仓库根目录的 chat_len_gt_1000_10_users.jsonl。

```bash
poetry run python "run_chat_jsonl_benchmark.py" prepare \
  "chat_len_gt_1000_10_users.jsonl" \
  --output-dir "outputs/bench"
```

### 产物

- outputs/bench/prepared_cases.json

## 如果输入是新的 filp 长上下文数据

```bash
poetry run python "run_chat_jsonl_benchmark.py" prepare \
  "data/chaiting_model175_long_context.raw.merge.ctx_gt200.h1k.jsonl" \
  --output-dir "outputs/bench" \
  --prepared-name "filp_prepared_cases.json"
```

### 说明

- 这份新数据现在已经兼容 `prepare`
- `messages` 结构会自动转成后续记忆提取使用的 `cases`
- `content_type=4` 的 JSON 包装消息会自动解包，只保留解包后的文本一次
- `prepare` 现在支持 `--max-users`
  - 例如只先抽 `10` 个用户：

```bash
poetry run python "run_chat_jsonl_benchmark.py" prepare \
  "data/chaiting_model175_long_context.raw.merge.ctx_gt200.h1k.jsonl" \
  --output-dir "outputs/bench" \
  --prepared-name "filp_prepared_cases.json" \
  --max-users 10
```

- `prepare` 完成后会直接打印统计摘要：
  - `conversation_count = ...`
  - `prepared_cases = ...`
  - `query_turn_count = ...`
  - `train_turn_count = ...`
  - `retrieval_pool_turn_count = ...`

### 产物

- outputs/bench/filp_prepared_cases.json

# 七、正式全量写入 mem0

```bash
poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework mem0 \
  --prepared-file "outputs/bench/filp_prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "pair_slice" \
  --run-prefix "mem0_full_20260311_a" \
  --max-workers 8 \
  --mem0-api-port 18000

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework mem0 \
  --prepared-file "outputs/bench/filp_prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "gpt-5-mini" \
  --ingest-mode "pair_slice" \
  --run-prefix "mem0_full_20260312_gpt5mini" \
  --max-workers 8 \
  --mem0-api-port 18000
```

## 如果你想按顺序每 10 条消息一组写入

```bash
poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework mem0 \
  --prepared-file "outputs/bench/filp_prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "window_10" \
  --run-prefix "mem0_filp_window10_4o_mini_0316" \
  --max-workers 8 \
  --mem0-api-port 18000
```

## 如果你想给 mem0 指定 fact/update prompt，并直连本地 vLLM

```bash
poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework mem0 \
  --prepared-file "outputs/bench/filp_prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "ignored-model-name" \
  --ingest-mode "window_10" \
  --run-prefix "mem0_filp_window10_local_vllm" \
  --max-workers 8 \
  --mem0-api-port 18000 \
  --mem0-fact-prompt-file "prompts/fact_lab/v2.3.txt" \
  --mem0-update-prompt-file "prompts/update_lab/update_v2.txt" \
  --local-vllm-endpoint "http://192.168.12.229:8000/v1"
```

## 说明

- `mem0` 的 `--ingest-mode` 同时承担"取哪些消息"和"怎么分组"的职责
- 当前 `mem0` 支持三种模式：
  - `user_only`：只取 `user` 消息，每条 `user` 单独入库
  - `pair_slice`：按相邻 `user -> assistant` 两条一组入库
  - `window_10`：按对话原始顺序每 `10` 条消息切一组，不重叠；最后不足 `10` 条也会作为最后一组入库
- 所以对 `mem0` 来说，`window_10` 是一个新的入库切分模式，不需要额外再配 batch size
- `--mem0-api-port` 建议显式传，避免误打到默认 `8000`
- `--mem0-fact-prompt-file` 和 `--mem0-update-prompt-file` 当前只对 `framework=mem0` 生效
- `--local-vllm-endpoint` 当前也只对 `framework=mem0` 生效；传入后会自动请求 `/v1/models`，并用解析出的模型名覆盖 `--model-name`
- `--run-prefix` 是必填，用来把同一批数据的不同轮实验隔离到不同 `runtime_user_id`
- `write` 过程中会把每个 conversation 的结果实时追加到：
  - `outputs/bench/write_runs/checkpoints/<write_result同名>.jsonl`
- 如果中途挂了，可以直接在同一组参数下补 `--resume` 续跑：

```bash
poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework mem0 \
  --prepared-file "outputs/bench/filp_prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "window_10" \
  --run-prefix "mem0_filp_window10_4o_mini_0316" \
  --max-workers 8 \
  --mem0-api-port 18000 \
  --resume
```

- `--resume` 会按 `conversation_id` 跳过 checkpoint / 最终 write_result 里已经存在的记录
- 如果你想重新完整跑一遍同一个 `run-prefix`，不要带 `--resume`
- `mem0` 当前已经支持 `--model-name`，比如 `gpt-4o-mini`、`gpt-5-mini`
- `mem0` 当前的 embedding provider 已切到 DashScope，所以如果你是新环境，至少要保证 `.env` 里有：
  - `DASHSCOPE_API_KEY`
  - 可选：`DASHSCOPE_EMBEDDING_MODEL`
  - 可选：`DASHSCOPE_EMBEDDING_BASE_URL`
  - 可选：`DASHSCOPE_EMBEDDING_DIMS`
- 如果你只是想稳定跑全量，不建议把 `mem0` 的 `--max-workers` 一开始就拉太高；建议先从 `4` 或 `8` 起步观察服务 CPU 和日志

# 八、正式全量写入 EverMemOS

```bash
poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework evermemos \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "pair_slice" \
  --run-prefix "ever_full_20260311_a" \
  --max-workers 8
```

## 说明

- 这两个 write 可以并行跑
- `--run-prefix` 现在是必填项，用来隔离不同批次/不同轮次实验的数据
- 如果不传 `--run-label`，默认就等于 `--run-prefix`
- 建议平时只传 `--run-prefix`，不要把两套命名复杂化
- 每次写入的具体 memory 事件，已经会记录进 write_result JSON 里

# 九、正式全量写入 MemU

```bash
export MEMU_MESSAGE_BATCH_SIZE=20
export MEMU_TASK_TIMEOUT_SEC=300
export MEMU_TASK_TIMEOUT_PER_MESSAGE_SEC=5
export MEMU_POLL_INTERVAL_SEC=1

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework memu \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "pair_slice" \
  --run-prefix "memu_full_20260312_a" \
  --max-workers 1 \
  --memu-api-port 18100
```

## 说明

- MemU 的运行隔离依赖 `--run-prefix` 进入 `runtime_user_id`
- 当前 benchmark 对 MemU 走纯 HTTP，不直接调 SDK/数据库
- 主命令结构不用改，还是原来的 `write` 命令；上面这些 `export` 只是把当前稳定参数固定下来
- 如果直接用大并发，很容易把长 task 堆起来，调试和正式跑数都不建议这么做
- `MemU` 这里要区分两个概念：
  - `--ingest-mode`
    - `user_only`：只把 `user` turn 送进去
    - `pair_slice`：把训练段里的全部 turn 都送进去
  - `MEMU_MESSAGE_BATCH_SIZE`
    - 控制这些消息最终按多少条一批提交给 `/memorize`
    - 例如设成 `10`，效果就是"按顺序每 10 条消息一批写入"
    - 这不是新的 `ingest_mode`，而是 `MemU` 自己的批处理参数
- 所以如果你想让 `MemU` 也变成"10 条消息一批"，不需要新增 `window_10`，直接：
  - `export MEMU_MESSAGE_BATCH_SIZE=10`

# 十、正式全量写入 MemOS

```bash
export MEMOS_MESSAGE_BATCH_SIZE=20
export MEMOS_WAIT_TIMEOUT_SEC=300
export MEMOS_POLL_INTERVAL_SEC=1

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework memos \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "pair_slice" \
  --run-prefix "memos_full_20260312_a" \
  --max-workers 1 \
  --memos-api-port 18001
```

## 说明

- 主命令结构不用改，还是原来的 `write` 命令；上面这些 `export` 只是把当前稳定参数固定下来
- `MemOS` 现在已经不是单次大请求同步硬等，而是 adapter 内部分批写入并等待 scheduler 空闲
- `MemOS` 这里也要区分两个概念：
  - `--ingest-mode`
    - `user_only`：只取 `user` turn
    - `pair_slice`：把训练段里的全部 turn 都送进去
  - `MEMOS_MESSAGE_BATCH_SIZE`
    - 控制这些消息最终按多少条一批调用 `/product/add`
    - 例如设成 `10`，效果就是"按顺序每 10 条消息一批写入"
    - 这不是新的 `ingest_mode`，而是 `MemOS` 自己的批处理参数
- 所以如果你想让 `MemOS` 也变成"10 条消息一批"，不需要新增 `window_10`，直接：
  - `export MEMOS_MESSAGE_BATCH_SIZE=10`

# 十一、正式全量写入 Zep

```bash
export ZEP_SNAPSHOT_TIMEOUT_SEC=5
export ZEP_RETRIEVE_SETTLE_SEC=15

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework zep \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "pair_slice" \
  --run-prefix "zep_full_20260312_a" \
  --max-workers 8 \
  --zep-api-port 18002
```

## 说明

- `Zep` 现在按"最终一致"处理，不再把 `/memory` 当成强 ready 检查
- `ZEP_SNAPSHOT_TIMEOUT_SEC` 控制写入后导出一次最佳努力快照的最长等待
- `ZEP_RETRIEVE_SETTLE_SEC` 控制检索前对新 session 的固定等待时间
- 如果 `stored_memory_snapshot_status` 或 `memory_snapshot_status` 是 `unavailable`，表示这次快照没及时取到，不代表 session 写入失败

# 十二、跑检索

## 先跑 mem0

```bash
poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/mem0__gpt-4o-mini__pair_slice__mem0_full_20260311_a.json" \
  --query-mode "query_only" \
  --output-dir "outputs/bench"
```

## 再跑 EverMemOS

```bash
poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/evermemos__gpt-4o-mini__pair_slice__ever_full_20260311_a.json" \
  --query-mode "query_only" \
  --output-dir "outputs/bench"
```

## 如果你要看带上下文的检索

```bash
--query-mode "ctx_plus_query"
```

## 再跑 MemU

```bash
export MEMU_POLL_INTERVAL_SEC=1

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/memu__gpt-4o-mini__pair_slice__memu_full_20260312_a.json" \
  --query-mode "query_only" \
  --output-dir "outputs/bench" \
  --memu-api-port 18100
```

## 再跑 MemOS

```bash
export MEMOS_POLL_INTERVAL_SEC=1

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/memos__gpt-4o-mini__pair_slice__memos_full_20260312_a.json" \
  --query-mode "query_only" \
  --output-dir "outputs/bench" \
  --memos-api-port 18001
```

## 再跑 Zep

```bash
export ZEP_RETRIEVE_SETTLE_SEC=15

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/zep__gpt-4o-mini__pair_slice__zep_full_20260312_a.json" \
  --query-mode "query_only" \
  --output-dir "outputs/bench" \
  --zep-api-port 18002
```

# 十三、汇总报告

```bash
poetry run python "run_chat_jsonl_benchmark.py" report \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench"
```

# 十四、关键产物位置

## 预处理数据

- outputs/bench/prepared_cases.json

## 最小 debug 验证产物

- outputs/debug_verify/prepared_cases.json
- outputs/debug_verify/write_runs/memos__gpt-4o-mini__pair_slice__memos_debug_20260312.json
- outputs/debug_verify/retrieval_runs/memos__gpt-4o-mini__pair_slice__memos_debug_20260312__query_only.json
- outputs/debug_verify/write_runs/memu__gpt-4o-mini__pair_slice__memu_debug_20260312.json
- outputs/debug_verify/retrieval_runs/memu__gpt-4o-mini__pair_slice__memu_debug_20260312__query_only.json

## 写入结果

- outputs/bench/write_runs/*.json

## 检索结果

- outputs/bench/retrieval_runs/*.json

## 汇总报告

- outputs/bench/report.json 或同目录下 report 产物

# 十五、最小 debug 闭环命令

## 先生成最小样本

```bash
poetry run python "run_chat_jsonl_benchmark.py" prepare \
  "chat_len_gt_1000_10_users.jsonl" \
  --output-dir "outputs/debug_verify" \
  --debug
```

## 跑 MemOS

```bash
export MEMOS_MESSAGE_BATCH_SIZE=20
export MEMOS_WAIT_TIMEOUT_SEC=300
export MEMOS_POLL_INTERVAL_SEC=1

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework memos \
  --prepared-file "outputs/debug_verify/prepared_cases.json" \
  --output-dir "outputs/debug_verify" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "pair_slice" \
  --run-prefix "memos_debug_20260312" \
  --max-workers 1 \
  --debug

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/debug_verify/prepared_cases.json" \
  --write-result "outputs/debug_verify/write_runs/memos__gpt-4o-mini__pair_slice__memos_debug_20260312.json" \
  --query-mode "query_only" \
  --output-dir "outputs/debug_verify" \
  --limit 5 \
  --debug
```

## 跑 MemU

```bash
export MEMU_MESSAGE_BATCH_SIZE=20
export MEMU_TASK_TIMEOUT_SEC=300
export MEMU_TASK_TIMEOUT_PER_MESSAGE_SEC=5
export MEMU_POLL_INTERVAL_SEC=1

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework memu \
  --prepared-file "outputs/debug_verify/prepared_cases.json" \
  --output-dir "outputs/debug_verify" \
  --model-name "gpt-4o-mini" \
  --ingest-mode "pair_slice" \
  --run-prefix "memu_debug_20260312" \
  --max-workers 1 \
  --debug

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/debug_verify/prepared_cases.json" \
  --write-result "outputs/debug_verify/write_runs/memu__gpt-4o-mini__pair_slice__memu_debug_20260312.json" \
  --query-mode "query_only" \
  --output-dir "outputs/debug_verify" \
  --limit 5 \
  --debug
```

# 十六、最常用的一套顺序

1. 起 mem0 依赖
2. 起 mem0 服务
3. 起 EverMemOS 依赖
4. 起 EverMemOS 服务
5. 起 MemU 依赖
6. 起 MemU 服务
7. 起 MemOS 依赖
8. 起 MemOS 服务
9. 起 Zep CE
10. prepare
11. write --framework mem0
12. write --framework evermemos
13. write --framework memu
14. write --framework memos
15. write --framework zep
16. retrieve 五边各跑一次
17. report

# 十七、单独跑 Fact Prompt Lab

## 先从 prepared cases 生成 fact cases

```bash
poetry run python "run_fact_prompt_lab.py" prepare-cases \
  --prepared-file "outputs/bench/filp_cases_10users.json" \
  --output-dir "outputs/prompt_lab" \
  --prepared-name "fact_cases.json" \
  --ingest-mode "window_10" \
  --max-size 100
```

## 走默认网关 / 环境变量配置

```bash
poetry run python "run_fact_prompt_lab.py" run \
  --fact-cases-file "outputs/prompt_lab/fact_cases.json" \
  --prompt-file "prompts/fact_lab/v2.3.txt" \
  --model-name "gpt-4o-mini" \
  --output-dir "outputs/prompt_lab" \
  --max-size 30
```

## 直连本地 vLLM OpenAI 兼容服务

```bash
poetry run python "run_fact_prompt_lab.py" run \
  --fact-cases-file "outputs/prompt_lab/fact_cases.json" \
  --prompt-file "prompts/fact_lab/v2.3.txt" \
  --model-name "ignored-model-name" \
  --local-vllm-endpoint "http://192.168.12.229:8000/v1" \
  --output-dir "outputs/prompt_lab" \
  --max-size 30
```

## 说明

- `--local-vllm-endpoint` 默认空；为空时继续走当前 `.env` / 网关里的 LLM 配置。
- 传了 `--local-vllm-endpoint` 后，会自动请求 `<endpoint>/models` 并取第一个模型 ID。
- 这种情况下 CLI 会用解析出的模型名覆盖 `--model-name`，所以示例里 `--model-name` 只是占位。
- 当前同样支持多 `--prompt-file`、多 `--model-name` 交叉运行；如果传了 `--local-vllm-endpoint`，实际会只使用解析出的那一个模型名。

# 十八、单独跑 Memory Simulator

## v2：走独立 light_memory / mem0-api

```bash
poetry run python "run_memory_simulator_v2.py" run \
  --input-file "data/chaiting_model175_long_context.raw.merge.ctx_gt200.h1k.jsonl" \
  --fact-prompt-file "prompts/fact_lab/v2.3.txt" \
  --update-prompt-file "prompts/update_lab/update_v2.txt" \
  --memory-api-base-url "http://127.0.0.1:8091" \
  --memory-api-label "light_memory" \
  --llm-log-file "/data/shi/online/release/light_memory/logs/mem0_llm_log.jsonl" \
  --output-dir "outputs/memory_simulator" \
  --max-size 10 \
  --max-rounds 5 \
  --task-workers 2 \
  --max-workers 4 --seed 74751
```

## 说明

- `v2` 入口是 `run_memory_simulator_v2.py`，旧的 `run_memory_simulator.py` 继续保留给原来的本地模拟链路。
- `v2` 不再传 `--model-name` 和 `--llm-channel`，只负责调用独立的 `light_memory` 写接口。
- `v2` 不再自己做 fact embedding 检索和 update prompt 拼装；这些都交给 `light_memory` / `mem0`。
- `facts / update_raw_response / actions / retrieved_old_memories` 都是从 `--llm-log-file` 对应的 `mem0` 请求日志里回解析出来的。
- 每轮仍然会保留 `memory_before / memory_after`，但这是 simulator 根据接口返回和 llm_logs 做的本地回放快照，不是直接从服务端导出的完整状态。
- `--input-file` 仍然直接读取原始对话 `jsonl`，不依赖 `prepared_cases.json`。
- 默认会按原始消息顺序做同角色合并，再按 `window_10` 切 round。
- `--use-filp-prefix` 默认开启，会优先用原始数据中的 `user_name / bot_name` 作为 prompt 前缀。
- 若 `light_memory` 当前没启动，`run_memory_simulator_v2.py` 会直接在写接口阶段失败。
