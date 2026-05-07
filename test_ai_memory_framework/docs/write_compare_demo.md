# 写入结果对比 Streamlit Demo

这个页面用于对比不同记忆系统在同一段对话上下文上的写入结果，直接读取仓库内已有的：

- `outputs/bench/write_runs/*.json`
- `outputs/bench/prepared_cases.json`

## 启动

先安装依赖：

```bash
poetry run python -m pip install -r "requirements-benchmark.txt"
```

启动页面：

```bash
poetry run streamlit run "streamlit_write_compare.py"
```

## 默认输入

- `write_runs` 目录：`outputs/bench/write_runs`
- `prepared_cases` 文件：`outputs/bench/prepared_cases.json`

这两个路径都可以在页面左侧直接改。

## 页面筛选项

- `选择结果文件`
  - 可同时选择多个 `write_result` JSON 做并排对比
- `基准文件`
  - 当前分组按这个文件的写入事件顺序切分
  - 其他文件按相同的源消息范围做对齐
- `conversation_id`
  - 选择要查看的那条对话
- `每组上下文包含多少个写入事件`
  - 控制把多少个连续写入事件合并成一个组
- `当前分组`
  - 选择当前要人工检查的组

## 页面展示内容

- 当前组上下文
  - 直接显示这段对话的原始 `user / assistant` 内容
- 各系统当前组写入记忆
  - 如果结果文件中记录了事件级写入记忆，会直接列出来
- 当前组命中的原始写入事件
  - 可展开查看对应的 `write_events`
- 该文件的全量快照记忆
  - 可展开查看最终导出的全量 memory snapshot

## 当前适配差异

- `mem0` / `MemOS`
  - 当前结果文件里事件级 memory 信息更完整
  - 页面里可以更直接地看到“这一组上下文写进去了什么”
- `EverMemOS` / `MemU`
  - 当前结果文件更偏事件状态和全量快照
  - 所以更适合结合：
    - 当前组上下文
    - 当前组命中的原始事件
    - 全量快照记忆
    一起人工判断
