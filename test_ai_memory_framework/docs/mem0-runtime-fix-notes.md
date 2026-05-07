# Mem0 运行时修复说明

更新时间：2026-03-20

## 1. 现在是否可以直接跑启动脚本

可以。

在当前这台机器、当前这个 Poetry 虚拟环境里，直接执行下面的命令即可：

```bash
poetry run bash "scripts/services/start_mem0_server.sh" \
  --daemon \
  --port 18000 \
  --log-file "logs/services/mem0_current.log"
```

前提：

- `mem0_server/docker-compose-db.yaml` 对应的依赖容器已经启动
- 仓库根目录 `.env` 已配置

## 2. 这次修复当前怎么接入

### 2.1 仓库内修复

这些修改在仓库里，跟随代码版本走：

- [`scripts/services/start_mem0_server.sh`](/data/shi/repos/test_ai_memory_framework/scripts/services/start_mem0_server.sh)
  - 默认 `unset PYTHONASYNCIODEBUG`
  - 默认导出 `MEM0_TELEMETRY=False`
  - 默认把 `HISTORY_DB_PATH` 收口到仓库内 `mem0_server/history/history.db`
- [`mem0_server/main.py`](/data/shi/repos/test_ai_memory_framework/mem0_server/main.py)
  - 支持 `MEM0_THREAD_POOL_WORKERS`
  - 增加 `close_memory_instance()`
  - `FastAPI lifespan` 关闭时主动清理 `Memory` 实例
  - `/configure` 替换实例前先关闭旧实例
- [`tests/mem0_server/test_mem0_thread_pool_patch.py`](/data/shi/repos/test_ai_memory_framework/tests/mem0_server/test_mem0_thread_pool_patch.py)
  - 补了线程池复用和实例关闭回归测试

### 2.2 Poetry editable `mem0` 源码依赖

当前不再推荐手改 `site-packages/mem0`。

当前仓库通过 Poetry path dependency 直接指向：

- `/data/shi/repos/mem0`

根目录 [`pyproject.toml`](/data/shi/repos/test_ai_memory_framework/pyproject.toml) 当前声明为：

- `mem0ai = {path = "/data/shi/repos/mem0", develop = true}`

所以当前已经生效的补丁都来自这份源码仓库本身，包括：

- 把 `Memory.add/get_all/search` 从“每次请求新建一个 `ThreadPoolExecutor`”改成“实例级共享 executor”
- 给 `Memory.close()` 补了 executor / telemetry / connection pool 的关闭逻辑
- 把 telemetry 改成复用同一个 client，不再每次请求新建 `Posthog()` 后台线程
- 给 `MemoryConfig` 增加 `thread_pool_workers`
- 给 `mem0` 增加了 `dashscope` embedding provider

## 3. 为什么需要两层修复

因为问题不是单一来源：

1. `mem0` 上游源码里，请求路径会频繁创建线程池
2. `mem0` telemetry 会在请求中额外创建 `Posthog` 后台线程
3. 启动环境里曾经错误继承了 `PYTHONASYNCIODEBUG="0"`，实际等价于开启 asyncio debug
4. 原先 embedding 走 `api.siliconflow.cn`，在当前环境下出现过 DNS 临时解析失败，导致写入长时间阻塞

所以只改启动脚本不够，`mem0` 源码本身也必须落到正式依赖路径上。

## 4. 这次修复解决了什么

### 4.1 已解决

- `mem0` 线程数不再出现 `10k+` 级别爆炸
- `GET /memories` 不再出现“每次请求 +1 后台线程”的线性增长
- `Memory` 实例切换和服务退出时，会显式释放旧资源
- 启动脚本默认规避了 telemetry 和 asyncio debug 两个高风险项
- `mem0` 的 embedding 默认切到了 DashScope，避免继续依赖之前不稳定的硅基流动 DNS 路径

### 4.2 仍需注意

- 如果你绕开仓库脚本，自己直接起 `uvicorn main:app`，那这些启动层保护不会自动生效
- 如果你重建 Poetry 虚拟环境，需要重新执行 `poetry install`
- 现在默认 `mem0_server/main.py` 配置已经去掉 graph store
- benchmark 正常跑数时仍建议让 adapter 先 `/configure`，不要把“依赖默认配置”当成主路径

## 5. 后续怎么用

### 5.1 当前环境继续使用

直接用仓库脚本启动：

```bash
poetry run bash "scripts/services/start_mem0_server.sh" \
  --daemon \
  --port 18000 \
  --log-file "logs/services/mem0_current.log"
```

这条路径会自动带上当前仓库内的保护性环境变量。

当前默认 embedding 配置为：

- provider: `dashscope`
- model: `text-embedding-v4`
- dims: `1024`
- api key: `DASHSCOPE_API_KEY`

如果你想确认当前虚拟环境里的 `mem0` 确实来自源码仓库，可执行：

```bash
poetry run python - <<'PY'
import mem0
print(mem0.__file__)
PY
```

输出应指向：

- `/data/shi/repos/mem0/mem0/__init__.py`

### 5.2 benchmark 写入

继续用现有命令即可，例如：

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

## 6. 如果后续换环境

这点必须明确：

- 仓库内修复会跟 git 走
- Poetry 依赖声明也会跟 git 走

也就是说：

- 当前环境里，`poetry install` 后直接跑脚本即可
- 新环境里，只要同样执行 `poetry install`，就会继续指向这份定制 `mem0` 源码

## 7. 推荐阅读顺序

如果你只关心怎么用，先看：

- [`HOW_TO_RUN.md`](/data/shi/repos/test_ai_memory_framework/HOW_TO_RUN.md)

如果你关心这次到底改了什么、改在哪、哪些是环境补丁，读这份文档：

- [`docs/mem0-runtime-fix-notes.md`](/data/shi/repos/test_ai_memory_framework/docs/mem0-runtime-fix-notes.md)

如果你关心完整排查证据链、线程增长现象和根因分析，读详细排查报告：

- [`report/mem0-thread-bloat-investigation.md`](/data/shi/repos/test_ai_memory_framework/report/mem0-thread-bloat-investigation.md)
