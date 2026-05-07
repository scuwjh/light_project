# mem0 写入中断与续跑修复记录

## 现象

- 执行 `python "run_chat_jsonl_benchmark.py" write ... --framework mem0` 时，部分 `POST /memories` 已经成功。
- 但主进程仍然在 `src/framework_adapters/mem0_adapter.py` 的 `capture_write_result()` 阶段被打挂。
- 直接表现为：
  - `GET /memories?user_id=...` 返回 `500`
  - `requests.exceptions.HTTPError` 没被 conversation 级兜底
  - `src/benchmark_pipeline.py` 在线程池里 `future.result()` 重新抛异常，整轮 `write` 退出

## 服务端根因

- `logs/services/mem0_current.log` 中可以看到对应报错：

```text
RuntimeError: cannot schedule new futures after shutdown
```

- 触发位置在 mem0 服务内部：
  - `mem0.memory.main.Memory.add()`
  - `mem0.memory.main.Memory.get_all()`

- 这说明当前全局 `Memory` 实例里的共享 `executor` 已经处于 shutdown 状态，但服务端还在继续复用这个旧实例。

## 对 benchmark 脚本的影响

- 写入主链路可能已经成功，但写后快照失败会让整个批次直接退出。
- 没有 checkpoint 时，已完成的 conversation 结果不会落盘。
- 再次手工重跑时，很难判断哪些 conversation 已经处理过。

## 本次修复

### 1. benchmark 写入改成 conversation 级容错

- 文件：`src/benchmark_pipeline.py`
- 处理方式：
  - `write_conversation()` 异常时，转成该 conversation 的错误结果，不再打挂整轮
  - `capture_write_result()` 异常时，写入：
    - `post_error_count`
    - `post_errors`
    - `stored_memory_snapshot_status = "error"`
  - 并发分支里的 `future.result()` 也做了兜底

### 2. 写入结果实时 checkpoint

- 文件：`run_chat_jsonl_benchmark.py`
- 新行为：
  - 每完成一个 conversation，就实时 append 到：
    - `write_runs/checkpoints/<write_result同名>.jsonl`
  - 即使中途中断，之前已完成的结果也不会丢

### 3. 增加 `--resume`

- 文件：`run_chat_jsonl_benchmark.py`
- 新行为：
  - 从 checkpoint 和最终 write_result 中读取已存在的 conversation 结果
  - 按 `conversation_id` 跳过，继续处理剩余 conversation

### 4. mem0 服务端自愈 shutdown executor

- 文件：`mem0_server/main.py`
- 新行为：
  - `get_memory_instance()` 会检测当前全局 `Memory` 实例的 `executor` 是否已 shutdown
  - 如果已 shutdown，就关闭旧实例并重建

### 5. mem0 导出快照改成软失败

- 文件：`src/framework_adapters/mem0_adapter.py`
- 新行为：
  - `capture_write_result()` 失败时返回结构化错误，不再 raise
  - `export_raw_storage()` 对单条导出失败改成记录 `storage_export_error`，继续导出其他条目

## 当前结论

- 这次用户看到的 “write 整轮跑挂” 不是主写入逻辑整体失败。
- 直接根因是：
  - mem0 服务端某一时刻持有了一个 `executor` 已 shutdown 的旧 `Memory` 实例
  - 写后快照 `GET /memories` 正好踩到这个坏实例
  - benchmark 脚本又没有 conversation 级容错，最终把整轮任务带挂

- 现在已经从两层做了修复：
  - 服务端：遇到 shutdown executor 自动重建实例
  - benchmark：单条失败不再拖垮整轮，并支持 checkpoint + `--resume`
