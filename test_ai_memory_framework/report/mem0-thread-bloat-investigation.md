# mem0 线程暴涨问题排查记录

更新时间：2026-03-16

## 0. 结论摘要

- 这次排查里最关键的技术证据，不是 `uvicorn` 本身，而是 `mem0` 上游包内部的 `ThreadPoolExecutor()` 使用方式。
- `mem0` 在 `add/get_all/search` 路径里，每次请求都会新建一个 `ThreadPoolExecutor()`：
  - [`site-packages/mem0/memory/main.py:369`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/main.py#L369)
  - [`site-packages/mem0/memory/main.py:693`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/main.py#L693)
  - [`site-packages/mem0/memory/main.py:832`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/main.py#L832)
- 当前机器 `os.cpu_count() = 32`，默认线程池上限是 32。高并发写入时，请求级线程池会与 Web 层线程、LLM/embedding/graph/DB 长耗时一起叠加，导致线程数异常膨胀。
- 因此，这个问题的关键根因应优先归到 `mem0` 上游线程模型，而不是本仓库自定义服务入口。

## 1. 现象

- 用户在 2026-03-16 反馈 `mem0` 服务进程长期高 CPU，并且线程数异常膨胀。
- 现场进程为：
  - `bash scripts/services/start_mem0_server.sh --foreground --port 18000 --log-file logs/services/mem0_current.log`
  - `python -m uvicorn main:app --host 0.0.0.0 --port 18000`
- 采样结果显示：
  - `PID=4044541`
  - `NLWP=10208`
  - `RSS≈412MB`
  - `CPU≈31.5%`

## 2. 现场证据

### 2.1 进程状态

- 进程 `4044541` 与其父进程 `4044532` 当时都处于 `T (stopped)` 状态。
- 这说明该进程后续已经被 `SIGSTOP` 挂起，不是仍在正常执行。
- 因此现场看到的 `%CPU` 是累计统计，不代表挂起后仍持续消耗 CPU。

### 2.2 asyncio warning 的直接原因

- 仓库根目录 [`.env`](/data/shi/repos/test_ai_memory_framework/.env#L53) 中存在：
  - `PYTHONASYNCIODEBUG="0"`
- 该值在 Python 中仍是非空字符串，会被当成真值，实际效果是开启 asyncio debug。
- 这与日志中大量类似以下 warning 一致：
  - `Executing <Task pending ...> took 29.xxx seconds`

结论：

- asyncio slow callback warning 的根因是环境变量配置错误。
- 它会增加事件循环调试开销，但不足以单独解释 `10208` 个线程。

### 2.3 mem0 服务入口本身较薄

- 本地服务入口在 [`mem0_server/main.py`](/data/shi/repos/test_ai_memory_framework/mem0_server/main.py)。
- 该文件主要做 FastAPI 路由转发，核心写入逻辑在：
  - [`mem0_server/main.py:153`](/data/shi/repos/test_ai_memory_framework/mem0_server/main.py#L153)
  - [`mem0_server/main.py:168`](/data/shi/repos/test_ai_memory_framework/mem0_server/main.py#L168)
  - [`mem0_server/main.py:197`](/data/shi/repos/test_ai_memory_framework/mem0_server/main.py#L197)
- 路由是同步 `def`，并未自行创建海量线程。

### 2.4 mem0 上游包内部每次请求都会创建线程池

- `mem0` 包内部在以下路径中，每次调用都会执行 `ThreadPoolExecutor()`：
  - [`site-packages/mem0/memory/main.py:369`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/main.py#L369)
  - [`site-packages/mem0/memory/main.py:693`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/main.py#L693)
  - [`site-packages/mem0/memory/main.py:832`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/main.py#L832)
- 这三处分别对应：
  - `add`
  - `get_all`
  - `search`
- 当前机器 `os.cpu_count() = 32`，Python 默认 `ThreadPoolExecutor()` 的 `max_workers = 32`。

这意味着：

- 单次请求进入 `mem0` 后，除了 Web 层线程，还会额外创建一个最多 32 worker 的线程池。
- 如果请求耗时较长且并发堆积，线程数会被非常快地放大。

## 3. benchmark 侧的放大因素

当前仓库 benchmark 写入逻辑并不是单请求串行慢慢打，而是会主动制造多路并发：

- 写入执行器支持 conversation 级并发：
  - [`src/benchmark_pipeline.py:217`](/data/shi/repos/test_ai_memory_framework/src/benchmark_pipeline.py#L217)
- CLI 默认暴露 `--max-workers` 参数：
  - [`run_chat_jsonl_benchmark.py:362`](/data/shi/repos/test_ai_memory_framework/run_chat_jsonl_benchmark.py#L362)
- `mem0` adapter 会把一个 conversation 拆成多次 `/memories` 请求顺序发送：
  - [`src/framework_adapters/mem0_adapter.py:166`](/data/shi/repos/test_ai_memory_framework/src/framework_adapters/mem0_adapter.py#L166)
  - [`src/framework_adapters/mem0_adapter.py:179`](/data/shi/repos/test_ai_memory_framework/src/framework_adapters/mem0_adapter.py#L179)
- 每个 conversation 写完后，还会再调用一次 `GET /memories` 抓快照：
  - [`src/framework_adapters/mem0_adapter.py:212`](/data/shi/repos/test_ai_memory_framework/src/framework_adapters/mem0_adapter.py#L212)

因此放大链路是：

- benchmark 侧 conversation 并发
- 每个 conversation 再拆成多次 HTTP 写入
- `mem0` 服务每次写入内部再创建线程池
- 写入流程包含 LLM / embedding / graph / DB 等长耗时操作
- 请求积压后，线程数异常膨胀

## 4. 归因判断

更准确的责任划分如下：

- 关键根因：`mem0` 上游包在请求路径内反复创建 `ThreadPoolExecutor()`，这是最核心的放大点。
- 主因：`mem0` 上游源码/服务线程模型存在明显放大风险。
- 次因：当前 benchmark 的并发写入方式把这个问题稳定打出来了。
- 额外放大项：`.env` 中错误开启了 asyncio debug。

换句话说：

- `10k` 线程不是 benchmark 单独“凭空制造”的。
- 但 benchmark 当前的请求模式确实会把 `mem0` 的线程模型弱点迅速放大。

## 5. 当前结论

截至 2026-03-16，已有较高把握确认以下结论：

1. `mem0` 线程暴涨问题的主要根因不在本仓库自定义服务入口，而在 `mem0` 上游包内部的线程使用方式。
2. benchmark 的并发写入逻辑是触发器和放大器，但不是唯一根因。
3. `.env` 中 `PYTHONASYNCIODEBUG="0"` 会错误开启 asyncio debug，这会制造额外 warning 和性能开销。
4. 该问题在大批量、长耗时、并发写入场景下风险最高。

## 6. 临时规避建议

在未修改 `mem0` 上游线程模型前，可先采用以下规避策略：

- 启动 `mem0` 服务前显式移除 `PYTHONASYNCIODEBUG`
- 将 `mem0` 全量写入的 `--max-workers` 降到 `1` 或 `2`
- 如仅验证向量记忆效果，优先减少 graph 相关负担
- 遇到重复跑实验，优先新开 collection / run prefix 隔离数据，不要通过重置数据库掩盖性能问题

## 7. 剩余线程增长点复盘

前面的线程池补丁解决了“单次请求内部创建一个 `ThreadPoolExecutor()`”这个主爆点，但后续仍观察到：

- 连续调用 `GET /memories` 时，线程数近似每请求 `+1`
- 该增长在 `GET /health` 上不存在
- 即使绕开 HTTP，直接在 Python 里连续调用 `Memory.get_all()`，线程数也会持续增长

### 7.1 定位结果

最终根因不在 FastAPI，也不在 AnyIO，而在 `mem0` 自己的 telemetry：

- [`site-packages/mem0/memory/telemetry.py:63`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/telemetry.py#L63)
- [`site-packages/mem0/memory/main.py:730`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/main.py#L730)

`Memory.get_all()` 每次都会调用 `capture_event("mem0.get_all", ...)`，而 `capture_event()` 之前的实现会：

1. 每次请求都新建一个 `AnonymousTelemetry()`
2. `AnonymousTelemetry()` 每次都会新建一个 `Posthog()` 客户端
3. `Posthog(sync_mode=False)` 默认会起一个 consumer 后台线程
4. 这些临时 telemetry client 没有在请求后关闭

所以表现就是：

- 每次 `get_all()` 大概率新增一个 `Thread-N`
- 线程名表现为普通 `Thread-3/4/5...`
- 关闭 `Memory` 实例后，线程池和连接池能回收，但这些临时 telemetry 线程会残留

### 7.2 对照实验

直接调用 `Memory.get_all()` 的实验结果：

- 起始线程数：`42`
- 连续 20 次 `get_all()` 后：`63`
- `close()` 后：`54`

进一步看线程名，新增的就是普通匿名线程：

- `Thread-3`
- `Thread-4`
- `Thread-5`

再做一个关闭 telemetry 的对照实验：

- 设置 `MEM0_TELEMETRY=False`
- 起始线程数：`9`
- 连续 10 次 `get_all()` 后：`10`
- `close()` 后：`1`

这个对照说明：

1. 剩余线性增长点与 telemetry 强相关
2. `pgvector/psycopg_pool` 会带来固定基础线程，但不是“每请求 +1”的根因

## 8. 当前实际修复

本次已经做了两层修复：

### 8.1 安装版 `mem0` 源码补丁

当前环境中的安装版 `mem0` 已额外修复 telemetry client 复用：

- [`site-packages/mem0/memory/telemetry.py`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/telemetry.py)
  - `capture_event()` 改为复用 `memory_instance._oss_telemetry`
- [`site-packages/mem0/memory/main.py:237`](/data/shi/miniconda3/lib/python3.12/site-packages/mem0/memory/main.py#L237)
  - `Memory.close()` 补充 telemetry shutdown

### 8.2 服务启动层默认关闭 telemetry

仓库里的启动脚本也已收口：

- [`scripts/services/start_mem0_server.sh`](/data/shi/repos/test_ai_memory_framework/scripts/services/start_mem0_server.sh)

默认会导出：

- `MEM0_TELEMETRY=False`

这意味着后续通过本仓库脚本启动 `mem0` 服务时，即使上游包未来回退，这个线程增长点也会被直接绕开。
