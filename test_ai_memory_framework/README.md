# test_ai_memory_framework

一个面向 `Mem0`、`EverMemOS`、`MemU`、`MemOS` 和 `Zep` 的记忆系统实验仓库，用来做统一的数据切分、写入评测、检索评测，以及结果对照查看。

这个仓库里同时存在两类内容：

1. 当前推荐使用的统一评测流水线
2. 早期探索阶段留下的单框架测试脚本和服务脚本

开始前先执行一次：

```bash
poetry install
```

## 服务启动与 benchmark 执行分离

当前约束已经明确：

- 服务启动单独走 `scripts/services/*.sh`
- benchmark/测试脚本不再负责起服务、杀端口或停服务
- 默认都支持后台启动
- `Zep` 按最终一致处理，benchmark 不再把 `/memory` 当成同步 ready 判定

可用脚本：

- [scripts/services/start_mem0_server.sh](scripts/services/start_mem0_server.sh)
- [scripts/services/start_evermemos.sh](scripts/services/start_evermemos.sh)
- [scripts/services/start_memos_deps.sh](scripts/services/start_memos_deps.sh)
- [scripts/services/start_memos_server.sh](scripts/services/start_memos_server.sh)
- [scripts/services/start_memu_deps.sh](scripts/services/start_memu_deps.sh)
- [scripts/services/start_memu_server.sh](scripts/services/start_memu_server.sh)
- [scripts/services/start_zep_ce.sh](scripts/services/start_zep_ce.sh)

常用参数：

- `--daemon` / `--foreground`
- `--log-file`
- `--pid-file`

示例：

```bash
poetry run bash "scripts/services/start_mem0_server.sh" \
  --daemon \
  --log-file "logs/services/mem0_server.log" \
  --pid-file "run/mem0_server.pid"

poetry run bash "scripts/services/start_evermemos.sh" \
  --daemon \
  --log-file "logs/services/evermemos.log" \
  --pid-file "run/evermemos.pid"
```

如果你只是想快速看懂项目，优先看这 6 个入口：

1. [run_chat_jsonl_benchmark.py](run_chat_jsonl_benchmark.py)
2. [scripts/services/start_mem0_server.sh](scripts/services/start_mem0_server.sh)
3. [scripts/services/start_evermemos.sh](scripts/services/start_evermemos.sh)
4. [scripts/services/start_memu_server.sh](scripts/services/start_memu_server.sh)
5. [scripts/services/start_memos_server.sh](scripts/services/start_memos_server.sh)
6. [scripts/services/start_zep_ce.sh](scripts/services/start_zep_ce.sh)

如果你当前要做 `mem0` 事实抽取 prompt 调优，直接看：

- [run_fact_prompt_lab.py](run_fact_prompt_lab.py)
- [prompts/fact_lab/mem0_user_official.txt](prompts/fact_lab/mem0_user_official.txt)
- [streamlit_fact_prompt_lab.py](streamlit_fact_prompt_lab.py)
- [docs/fact-prompt-lab.md](docs/fact-prompt-lab.md)

如果你当前要做多轮记忆形成过程模拟，直接看：

- [run_memory_simulator.py](run_memory_simulator.py)
- [streamlit_memory_simulator.py](streamlit_memory_simulator.py)
- [docs/memory-simulator.md](docs/memory-simulator.md)

如果你想一次打开当前目录下的所有 `streamlit_*.py` 页面，直接运行统一入口：

```bash
poetry run streamlit run streamlit_all_pages.py
```

这个入口会自动发现仓库根目录下现有的 Streamlit 页面，并在同一个网页侧边栏里切换；原来的单页面脚本仍然可以继续单独运行。

## Mem0 修复说明

`Mem0` 这边最近做过一轮运行时稳定性修复。

如果你当前就在这台机器、并且已经执行过 `poetry install`，直接跑下面这条命令即可：

```bash
poetry run bash "scripts/services/start_mem0_server.sh" \
  --daemon \
  --port 18000 \
  --log-file "logs/services/mem0_current.log"
```

当前推荐的 `mem0` 运行方式已经统一成一层：

- 仓库代码走 git
- `mem0` 源码通过 Poetry editable 依赖指向 `/data/shi/repos/mem0`

也就是说，这个仓库里的脚本和服务不再依赖手改 `site-packages/mem0`。

另外，`mem0` 的 embedding 默认也已经切到阿里云 DashScope：

- key 读取：`DASHSCOPE_API_KEY`
- 默认模型：`text-embedding-v4`
- 默认维度：`1024`

如果你需要确认当前虚拟环境是否已经切到这份定制源码，可以执行：

```bash
poetry run python - <<'PY'
import mem0
print(mem0.__file__)
PY
```

输出应指向：

- `/data/shi/repos/mem0/mem0/__init__.py`

详细说明看这里：

- [`HOW_TO_RUN.md`](HOW_TO_RUN.md)
- [`docs/mem0-runtime-fix-notes.md`](docs/mem0-runtime-fix-notes.md)
- [`report/mem0-thread-bloat-investigation.md`](report/mem0-thread-bloat-investigation.md)

## 仓库目标

统一比较不同记忆框架在以下环节中的行为：

- 写入阶段：同一份对话数据，按不同 ingest mode 写入框架
- 检索阶段：同一份 query turn，按不同 retrieval strategy 检索框架结果
- 导出阶段：标准化输出中间产物和评测结果，方便复盘和前端展示

当前仓库已经沉淀出一套协议化目录：

- `EverMemOS/`: 上游 EverMemOS 子目录，包含服务实现、官方文档和 docker 配置
- `src/data_prep/`: 对话整理、turn 合并、切分、query 采样
- `src/framework_adapters/`: Mem0 / EverMemOS / MemU / MemOS / Zep 适配器
- `src/retrieval_strategies/`: 检索策略
- `src/runners/`: 写入与检索执行器
- `scripts/`: 推荐使用的统一入口
- `web/`: 结果查看前端

## 当前前置条件

在直接运行脚本之前，先注意这几个事实。

### 1. 仓库已经内置 `EverMemOS/`

多处脚本默认仓库根目录下存在一个 `EverMemOS/` 目录，并且可在其中执行：

```bash
uv run python src/run.py
```

现在这个前提已经满足。`EverMemOS/` 已经作为仓库子目录被纳入版本控制，路径就是：

```text
test_ai_memory_framework/
├── EverMemOS/
├── scripts/
├── src/
└── ...
```

如果你要运行涉及 EverMemOS 的脚本，至少要先完成它自己的本地初始化：

```bash
cd "EverMemOS"
docker compose up -d
uv sync
uv run python src/run.py --env-file "../.env"
```

健康检查：

```bash
curl "http://localhost:1995/health"
```

说明：

- `docker compose up -d` 会启动 MongoDB、Elasticsearch、Milvus、Redis
- EverMemOS 主应用默认仍是本地 `uv run python src/run.py`
- 根仓库里的适配器默认访问 `http://localhost:1995`

### 2. Mem0 依赖本地 PostgreSQL pgvector

统一写入流水线里的 `Mem0Adapter` 默认连接：

- host: `localhost`
- port: `8432`
- dbname: `postgres`
- user: `postgres`
- password: `postgres`
- collection_name: `memories`

仓库里现成提供了 Docker Compose：

- [mem0_server/docker-compose-db.yaml](mem0_server/docker-compose-db.yaml)
- [mem0_server/docker-compose.yaml](mem0_server/docker-compose.yaml)

如果只是给评测脚本准备数据库，通常先起：

```bash
docker compose -f "mem0_server/docker-compose-db.yaml" up -d
```

### 3. 所有密钥和服务地址统一维护在仓库根目录 `.env`

当前 benchmark CLI、`scripts/services/start_mem0_server.sh`、`scripts/services/start_evermemos.sh`、`scripts/services/start_memu_server.sh` 都会优先读取根目录 `.env`。

推荐至少维护这些变量：

- `MEMORY_LLM_API_KEY`
- `MEMORY_LLM_BASE_URL`
- `MEMORY_LLM_MODEL`
- `MEMORY_EMBEDDING_API_KEY`
- `MEMORY_EMBEDDING_BASE_URL`
- `MEMORY_EMBEDDING_MODEL`
- `MEMORY_RERANK_API_KEY`（可选）
- `MEMORY_RERANK_BASE_URL`（可选）
- `MEMORY_RERANK_MODEL`（可选）
- `MEMU_API_PORT`
- `MEMU_POSTGRES_PORT`
- `MEMU_TEMPORAL_PORT`
- `MEMU_TEMPORAL_UI_PORT`

当前仓库使用的推荐值如下：

```bash
MEMORY_LLM_BASE_URL="http://192.168.12.226:7000/v1"
MEMORY_LLM_MODEL="gpt-4o-mini"
MEMORY_EMBEDDING_BASE_URL="https://api.siliconflow.cn/v1"
MEMORY_EMBEDDING_MODEL="Qwen/Qwen3-Embedding-8B"
MEMORY_RERANK_BASE_URL="https://api.siliconflow.cn/v1/rerank"
MEMORY_RERANK_MODEL="Qwen/Qwen3-Reranker-4B"
```

示例：

```bash
cat > ".env" <<'EOF'
MEMORY_LLM_BASE_URL="http://192.168.12.226:7000/v1"
MEMORY_LLM_MODEL="gpt-4o-mini"
MEMORY_EMBEDDING_BASE_URL="https://api.siliconflow.cn/v1"
MEMORY_EMBEDDING_MODEL="Qwen/Qwen3-Embedding-8B"
MEMORY_RERANK_BASE_URL="https://api.siliconflow.cn/v1/rerank"
MEMORY_RERANK_MODEL="Qwen/Qwen3-Reranker-4B"
EOF
```

不要再单独维护 `EverMemOS/.env`，避免 benchmark、mem0 服务、EverMemOS 服务三套配置漂移。

## 推荐主流程

这是当前推荐保留和继续维护的入口，服务启动与 benchmark 执行已经分离。

### 第 1 步：先单独启动服务

```bash
poetry run bash "scripts/services/start_mem0_server.sh" \
  --daemon \
  --log-file "logs/services/mem0_server.log" \
  --pid-file "run/mem0_server.pid"

poetry run bash "scripts/services/start_evermemos.sh" \
  --daemon \
  --log-file "logs/services/evermemos.log" \
  --pid-file "run/evermemos.pid"

poetry run bash "scripts/services/start_memu_deps.sh" up

poetry run bash "scripts/services/start_memu_server.sh" \
  --daemon \
  --api-log-file "logs/services/memu_api.log" \
  --worker-log-file "logs/services/memu_worker.log" \
  --api-pid-file "run/memu_api.pid" \
  --worker-pid-file "run/memu_worker.pid"
```

### 第 2 步：准备 `prepared_cases.json`

```bash
poetry run python "run_chat_jsonl_benchmark.py" prepare \
  "chat_len_gt_1000_10_users.jsonl" \
  --output-dir "outputs/bench"
```

输出：

- `prepared_cases.json`

### 第 3 步：分别写入 mem0 / EverMemOS / MemU

```bash
poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework mem0 \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --run-prefix "mem0_full_20260311_a" \
  --mem0-api-port 18000 \
  --max-workers 8

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework evermemos \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --run-prefix "ever_full_20260311_a" \
  --max-workers 8

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework memu \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --run-prefix "memu_full_20260312_a" \
  --memu-api-port 18100 \
  --max-workers 8
```

这一步只写入，不负责起服务，因此你可以把两个 framework 分开并行跑。
`--run-prefix` 现在是必填项，用来隔离数据库中的不同实验批次。

### 第 4 步：分别做检索

```bash
poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/mem0__gpt-4o-mini__pair_slice__bench_xxx.json" \
  --query-mode query_only \
  --output-dir "outputs/bench"

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/evermemos__gpt-4o-mini__pair_slice__bench_xxx.json" \
  --query-mode ctx_plus_query \
  --output-dir "outputs/bench"

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/memu__gpt-4o-mini__pair_slice__memu_full_20260312_a.json" \
  --query-mode query_only \
  --output-dir "outputs/bench" \
  --memu-api-port 18100
```

### 第 5 步：汇总报告

```bash
poetry run python "run_chat_jsonl_benchmark.py" report \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench"
```

主要产物：

- `prepared_cases.json`
- `write_runs/*.json`
- `retrieval_runs/*.json`
- `benchmark_report.json`

## 历史入口

下面这些脚本仍然保留，但已经不再是推荐主路径：

- [run_chat_jsonl_framework_tests.py](run_chat_jsonl_framework_tests.py)：历史一站式脚本，内部仍带旧逻辑
- [run_chat_jsonl_parallel_matrix.py](run_chat_jsonl_parallel_matrix.py)：旧 matrix 包装器
- [scripts/build_conversation_splits.py](scripts/build_conversation_splits.py)
- [scripts/run_write_matrix.py](scripts/run_write_matrix.py)
- [scripts/run_retrieval_matrix.py](scripts/run_retrieval_matrix.py)

## 一步式入口

[run_chat_jsonl_framework_tests.py](run_chat_jsonl_framework_tests.py) 是一个更早的一站式脚本，现已进入 `deprecated` 状态。

它会直接读取聊天 JSONL，然后：

- 解析和清洗原始对话
- 选择用户 turn 或 user+assistant pair slice
- 调起 `mem0` / `EverMemOS`
- 导出 prepared dataset
- 导出原始存储
- 生成总报告

常见用法：

```bash
python3 "run_chat_jsonl_framework_tests.py" \
  "chat_len_gt_1000_10_users.jsonl" \
  --prepare-only
```

```bash
python3 "run_chat_jsonl_framework_tests.py" \
  "chat_len_gt_1000_10_users.jsonl" \
  --frameworks mem0 \
  --modes user_only pair_slice
```

```bash
python3 "run_chat_jsonl_framework_tests.py" \
  "chat_len_gt_1000_10_users.jsonl" \
  --llm-model-variants gpt-4o-mini gpt-5-mini \
  --max-user-turns-per-user 80 \
  --max-pairs-per-user 80
```

如果你只是想快速把一份 JSONL 跑通，而不是严格区分写入矩阵和检索矩阵，这个脚本最省事。

## 目录说明

```text
.
├── EverMemOS/                       # 上游 EverMemOS 子目录
├── chat_len_gt_1000_10_users.jsonl   # 示例输入数据
├── mem0_server/                      # Mem0 本地 REST 服务与 Docker 配置
├── outputs/                          # 运行产物
├── scripts/                          # 推荐使用的统一入口
├── src/                              # 评测核心实现
├── tests/                            # 单元测试
├── web/                              # 结果查看前端
├── run_chat_jsonl_benchmark.py       # 当前推荐 benchmark 入口
├── run_chat_jsonl_framework_tests.py # 历史一站式入口（deprecated）
├── run_chat_jsonl_parallel_matrix.py # 历史 matrix 包装器（deprecated）
└── README.md
```

## 脚本索引

### 推荐维护的脚本

| 文件 | 作用 |
| --- | --- |
| [scripts/build_conversation_splits.py](scripts/build_conversation_splits.py) | 从原始 JSONL 构建 `dataset_manifest.json` 和 `conversation_splits.json` |
| [scripts/run_write_matrix.py](scripts/run_write_matrix.py) | 统一执行写入矩阵，输出 `write_runs/` 和原始存储快照 |
| [scripts/run_retrieval_matrix.py](scripts/run_retrieval_matrix.py) | 基于 `write_runs/` 和 `conversation_splits.json` 跑检索矩阵 |
| [run_chat_jsonl_benchmark.py](run_chat_jsonl_benchmark.py) | 当前推荐的 benchmark CLI 入口 |
| [run_chat_jsonl_framework_tests.py](run_chat_jsonl_framework_tests.py) | 历史一站式批量测试入口（deprecated） |
| [run_chat_jsonl_parallel_matrix.py](run_chat_jsonl_parallel_matrix.py) | 历史 matrix 包装器（deprecated） |

### 单框架验证脚本

| 文件 | 作用 |
| --- | --- |
| [test_evermemos.py](test_evermemos.py) | 用固定示例对话测试 EverMemOS 存储与检索 |
| [test_evermemos_full.py](test_evermemos_full.py) | 自动启动 EverMemOS，执行完整闭环验证 |
| [mem0_server/test_mem0.py](mem0_server/test_mem0.py) | 最小化 Mem0 功能验证 |
| [mem0_server/test_mem0_full.py](mem0_server/test_mem0_full.py) | 生成 100 条模拟对话并测试 Mem0 |

### 服务与辅助脚本

| 文件 | 作用 |
| --- | --- |
| [mem0_server/main.py](mem0_server/main.py) | 提供 Mem0 本地 REST API |
| [reset_mem0_db.py](reset_mem0_db.py) | 删除 `memories` 表，重置 Mem0 PostgreSQL 存储 |

## 结果产物说明

统一流程中常见的文件有：

- `dataset_manifest.json`: 数据集元信息、实验单元定义
- `conversation_splits.json`: 每条会话的 turn 切分、train pool、retrieval pool、query turn
- `write_runs/*.json`: 每个实验单元的写入结果
- `retrieval_runs/**/*.json`: 每个实验单元在每个策略下的检索结果
- `framework_test_report.json`: 某次运行的汇总报告
- `mem0_raw_storage_*.json`: Mem0 原始存储导出
- `evermemos_raw_storage_*.json`: EverMemOS 原始存储导出

## 测试

后端测试位于 `tests/`，按模块划分：

- `tests/data_prep/`
- `tests/experiment_protocol/`
- `tests/framework_adapters/`
- `tests/retrieval_strategies/`
- `tests/runners/`

前端测试位于：

- `web/src/__tests__/`

如果只是看现有单测布局，可以先跑：

```bash
pytest "tests"
```

前端测试：

```bash
cd "web"
npm run test
```

## 维护建议

如果你后面继续整理这个仓库，建议按下面的优先级理解：

1. 先把 `scripts/` + `src/` 的统一评测流程看明白
2. 再把 `run_chat_jsonl_framework_tests.py` 当作兼容入口看
3. 最后再处理 `test_*.py` 这批历史验证脚本

如果你的目标是继续做协议化评测，而不是临时手工验证，尽量不要再往根目录新增新的 `test_xxx.py` 入口，优先把能力沉到：

- `src/data_prep/`
- `src/framework_adapters/`
- `src/retrieval_strategies/`
- `src/runners/`
- `scripts/`

这样后续维护成本最低。
