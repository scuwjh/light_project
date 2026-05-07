# Streamlit 选择状态持久化方案总结

## 目标

这份文档总结一种可复用的 Streamlit UI 状态持久化方案，重点解决下面这类问题：

- 侧边栏筛选项较多，用户每次刷新页面都要重新选择
- 多级联动筛选存在上游选项变化、下游选项失效的问题
- 希望状态保留在浏览器端，不额外引入服务端状态文件

适用场景：

- Streamlit Demo
- 内部分析工具
- 轻量实验面板
- 多筛选、多视图切换的小型页面

## 先区分 3 种状态

做 Streamlit 页面时，先区分这 3 种状态，不要一上来只想到 `st.session_state`。

### 1. 单次 rerun 内的控件状态

这类状态只需要在同一个 Streamlit session 内稳定存在。

适合：

- 折叠面板开关
- 当前 tab
- 当前表格分页位置

通常 `st.session_state` 就够了。

### 2. 浏览器刷新后仍要保留的状态

这类状态要求用户按浏览器刷新后还能恢复。

适合：

- 筛选器
- 当前 case / round
- 模型选择
- prompt 版本选择

这类状态只靠 `st.session_state` 不够稳，因为浏览器刷新后常常会新建 session。

### 3. 需要跨浏览器 / 跨设备共享的状态

这类状态已经不属于简单前端缓存，而是配置或数据。

适合：

- 用户偏好设置
- 项目级默认筛选
- 团队共享配置

这时应该考虑后端存储或正式配置文件，而不是 localStorage。

## 常见方案对比

### `st.session_state`

优点：

- 原生能力
- 使用最简单
- 适合处理 rerun

缺点：

- 浏览器刷新后不可靠
- 无法覆盖“重新打开页面仍恢复”的诉求

适用结论：

- 只适合 session 内状态，不适合浏览器持久化

### URL query params

优点：

- 可以复制链接分享
- 无需额外依赖

缺点：

- 多筛选条件时 URL 很快变长
- 多级联动下容易出现残留参数
- 复杂页面里维护成本不低

适用结论：

- 更适合少量、稳定、可分享的参数
- 不适合重筛选、重交互页面里的大批量 UI 状态

### 浏览器 localStorage

优点：

- 刷新后仍保留
- 实现成本适中
- 不污染服务端目录
- 对用户透明

缺点：

- 只在当前浏览器内生效
- 不是共享配置
- 需要接一个前端桥接组件

适用结论：

- 对大多数 Streamlit 筛选页，这是最平衡的方案

## 推荐方案

对于“刷新后保留选择状态”的需求，推荐采用：

- `localStorage` 负责跨刷新持久化
- `st.session_state` 负责当前 rerun 周期内的控件稳定

不要只做其中一层。

原因是：

- 只用 `session_state`，刷新会丢
- 只用 `localStorage`，当前运行轮次里控件状态同步会变脆

两层配合更稳。

## 推荐实现结构

建议把页面状态存成浏览器里的一个总 JSON 对象，而不是每个控件散落一个 key。

推荐结构：

```json
{
  "page_mode": "记忆演化",
  "selected_data_sources": ["locomo"],
  "selected_model_names": ["gpt-4.1"],
  "selected_case_id": "case_001",
  "selected_round_index": 3
}
```

这样做的好处：

- 读取和写回逻辑简单
- 调试时可以一次看完整状态
- 后续加字段更容易管理版本

## 推荐代码职责拆分

即使保持单文件，也建议把职责分清楚。

### 1. 读取浏览器缓存

职责：

- 从 localStorage 取总 JSON
- 做 JSON 解析
- 兜底非法值

函数建议：

- `load_persisted_ui_state()`

### 2. 当前 session 内缓存

职责：

- 避免同一次渲染里反复读组件
- 为当前控件提供稳定值

函数建议：

- `get_persisted_ui_state()`

### 3. 写回浏览器缓存

职责：

- 更新总状态对象
- 回写 localStorage
- 避免相同值重复写入

函数建议：

- `persist_ui_state_value(key, value)`

### 4. 控件包装层

职责：

- 统一把 `multiselect` / `selectbox` / `radio` 接入持久化逻辑
- 每个控件都走同一套恢复与写回流程

函数建议：

- `persistent_multiselect()`
- `persistent_selectbox()`
- `persistent_radio()`

## 控件恢复的正确顺序

控件状态恢复建议按下面顺序做：

1. 读取 localStorage 中的旧值
2. 用当前页面的可选项校验旧值是否合法
3. 如果合法，恢复旧值
4. 如果不合法，回退到默认值
5. 用户修改后，立即写回 localStorage

这个顺序很重要。

如果不做合法性校验，最容易出现的问题是：

- 上游筛选条件变了
- 下游控件的旧值已经不在 options 里
- 页面直接报错，或者控件状态错乱

所以“旧值合法性过滤”是这个方案里必须保留的一步。

## 实现时的依赖策略

如果项目本身就是 Poetry 项目，建议把 Streamlit 相关依赖正式写入 `pyproject.toml`，不要依赖当前 shell 里手工装好的环境。

原因：

- 后续别人能复现
- 依赖冲突能在锁文件层面暴露
- 页面运行路径更正式

这一步要注意检查依赖兼容性，尤其是：

- `streamlit`
- `pandas`
- `pyarrow`

例如某些 Streamlit 版本会要求 `pandas < 3`，如果仓库已经升到 `pandas 3`，Poetry 会直接解依赖失败。这个问题应该在依赖层解决，而不是靠临时换环境绕过。

## 推荐保留哪些状态

优先持久化真正影响浏览效率的状态：

- 页面模式
- 侧边栏筛选器
- 当前对象 ID
- 当前轮次 / 页码 / tab
- 主选择框

不建议一开始就把所有控件都持久化。

例如这些通常没必要优先持久化：

- 临时按钮点击结果
- 一次性下载参数
- 短生命周期调试开关

原则是：

- 用户每次都要重新选，且重新选成本高的，优先持久化
- 只是瞬时交互状态的，先不要持久化

## 建议保留一个“清空 UI 缓存”入口

如果页面用了 localStorage，建议同步提供一个显式入口来清理浏览器状态。

原因：

- 用户可能想回到默认筛选
- localStorage 保留太久后，旧状态可能影响排查
- 页面逻辑升级后，老缓存可能与新控件不完全兼容

这个入口可以是：

- `清空选择缓存`
- `重置筛选状态`

注意和 `st.cache_data.clear()` 区分开。

两者不是一回事：

- `st.cache_data.clear()` 清的是服务端数据缓存
- localStorage 清的是浏览器 UI 状态

## 推荐验证方式

对这种 Streamlit 小工具，不一定先写 pytest，更实际的验证顺序是：

1. 验证语法
2. 验证模块可导入
3. 验证 `streamlit run` 能启动
4. 手工刷新浏览器，确认状态恢复
5. 修改上游筛选，确认下游失效值能自动回退

最少建议执行：

```bash
poetry run python -m py_compile streamlit_memory_simulator.py
poetry run python -c "import streamlit_memory_simulator"
poetry run streamlit run streamlit_memory_simulator.py --server.headless true --server.port 8511
```

然后在浏览器里重点验证：

- 首次进入页面能正常加载
- 修改筛选后，刷新页面仍保留
- 换一组上游筛选后，下游控件不会因旧值失效而崩掉

## 一个实用判断标准

如果你的需求是下面这句：

“我不想每次刷新页面都重新选一遍”

优先考虑 `localStorage`。

如果你的需求是下面这句：

“我想把当前页面状态发给别人复现”

优先考虑 query params。

如果你的需求是下面这句：

“我只是想让一次交互里的状态别丢”

优先考虑 `st.session_state`。

## 最终建议

后续做 Streamlit 页面时，可以默认遵循下面这套判断：

- 先判断状态需要活多久
- 刷新后要保留的，优先上 `localStorage`
- session 内状态，继续用 `st.session_state`
- 需要分享链接的少量状态，再考虑 query params
- 多级联动筛选一定做“旧值合法性过滤”
- 依赖写进 Poetry，不靠临时环境

这套方案的核心不是“给控件加缓存”，而是把 UI 状态生命周期分层管理：

- session 内状态
- 浏览器持久化状态
- 项目级共享配置

一旦这三层分清楚，后续 Streamlit 页面里的状态问题会少很多。
