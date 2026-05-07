# Psychic Advisor AI - Claude Code Context

## 项目概览

**Psychic Advisor AI** 是一个基于 LangGraph 的多专家智能顾问系统，通过智能路由将用户请求分发给不同的专家（Expert）处理。

### 核心特性

- **智能路由**：根据用户意图和对话历史，自动选择最合适的专家
- **多专家协作**：支持 process、interpret、payment、exploratory 四种专家类型
- **状态缓存**：基于 order_id 的状态缓存，支持 3 分钟 TTL 自动过期
- **结构化输出**：使用 Pydantic 模型确保类型安全和结构化响应

### 技术栈

- **LangGraph**：工作流编排和状态管理
- **LangChain**：LLM 集成和提示词工程
- **FastAPI**：高性能异步 REST API
- **Pydantic**：数据验证和序列化

---

## 架构设计

### LangGraph 工作流

`graph.py` 定义了完整的工作流。流程概览：

**入口**：`program_guard` → `router`

**路由分支**：
- `expert == "process"`：经过 `user_intent_clf` 意图分类
- 其他 expert：直接进入 `generator`

**后续流程**：`generator` → `zodiac_checker` → `checker` → 结束

详情见 `graph.py:build_graph()` 函数。

### 状态管理 (GraphState)

`state/graph_state.py` 定义了工作流的完整状态类型，包括：

- **会话数据**：`order_id`, `star_name`, `product`, `history` 等
- **路由结果**：`selected_expert`, `router_output`
- **意图分类**：`user_intent`, `user_intent_reason`, `update_intent_user_msg_cnt`
- **生成结果**：`draft_response`, `final_response`
- **检查结果**：`check_passed`, `check_errors`

具体字段定义见 `state/graph_state.py:GraphState`。

### 状态缓存系统 (StateCache)

`utils/state_cache.py` 实现了基于 order_id 的状态缓存：

- **缓存键**：order_id
- **TTL**：180 秒（3 分钟）
- **清理策略**：惰性清理（每次读写时检查并清理过期条目）
- **线程安全**：单线程事件循环，无需加锁

```python
# 使用示例
from utils.state_cache import get_state_cache

cache = get_state_cache()

# 写入缓存
cache.set(
    order_id="order_123",
    user_intent="具体问题",
    user_intent_reason="用户询问具体事件",
    update_intent_user_msg_cnt=3,
)

# 读取缓存
cached = cache.get("order_123")
if cached and not cached.is_expired():
    # 使用缓存
    user_intent = cached.user_intent
```

### 专家类型 (ExpertType)

`config.py` 定义了支持的专家类型：

```python
class ExpertType(str, Enum):
    PROCESS = "process"       # 流程专家：处理具体问题
    INTERPRET = "interpret"   # 解读专家：分析解读
    PAYMENT = "payment"       # 支付专家：处理支付相关
    EXPLORATORY = "exploratory"  # 探索专家：开放式对话
```

---

## 核心组件

### Nodes（节点）

所有节点位于 `nodes/` 目录，实现 `async def node(state: GraphState) -> dict[str, Any]` 接口。

| 节点 | 文件 | 职责 | 输出字段 |
|------|------|------|----------|
| program_guard | `program_guard.py` | 强制决策检查（支付催单） | `force_expert`, `recommand_experts`, `recommand_skills` |
| router | `router.py` | 智能选择专家类型 | `selected_expert`, `router_output` |
| user_intent_clf | `user_intent_clf.py` | 用户意图分类（仅 process expert） | `user_intent`, `user_intent_reason`, `update_intent_user_msg_cnt` |
| generator | `generator.py` | 生成最终响应 | `draft_response`, `final_response` |
| zodiac_checker | `zodiac_checker.py` | 注入星座相关内容 | `final_response` |
| checker | `checker.py` | 质量验证和错误检测 | `check_passed`, `check_errors` |

### Prompts（提示词）

`prompts/` 目录包含所有系统提示词：

```
prompts/
├── __init__.py              # 导出统一接口
├── router_prompt.py         # 路由器提示词
├── router_prompt_zh.py      # 中文路由器提示词
├── core_shell.py            # 核心 shell 模板
└── experts/
    └── user_intent_clf.py   # 用户意图分类 prompt
```

### State（状态）

`state/graph_state.py` 定义了完整的状态类型，包括：
- `RouterOutput`：路由器的结构化输出模型
- `GraphState`：LangGraph 工作流的完整状态

### Utils（工具函数）

`utils/` 目录包含辅助功能：

| 文件 | 功能 |
|------|------|
| `state_cache.py` | 状态缓存管理 |
| `llm_monitoring.py` | LLM 调用监控和日志 |
| `logging_config.py` | JSON 结构化日志配置 |
| `conv.py` | 对话历史转换工具 |
| `zodiac_detect.py` | 星座检测 |
| `snowflake.py` | 雪花 ID 生成 |

---

## 开发指南

### 添加新节点

1. 在 `nodes/` 目录创建新文件（如 `new_node.py`）
2. 实现节点函数：

```python
from typing import Any
from state import GraphState

async def new_node(state: GraphState) -> dict[str, Any]:
    """
    新节点描述

    Args:
        state: 当前图状态

    Returns:
        dict: 状态更新字段
    """
    # 业务逻辑
    return {
        "output_field": "value",
    }
```

3. 在 `nodes/__init__.py` 中导出：

```python
from .new_node import new_node

__all__ = [
    # ... 其他导出
    "new_node",
]
```

4. 在 `graph.py` 中添加节点和边：

```python
from nodes import new_node

# 添加节点
workflow.add_node("new_node", new_node)

# 添加边
workflow.add_edge("new_node", "next_node")
```

### 添加新 Expert 类型

1. 在 `config.py` 中扩展 `ExpertType`：

```python
class ExpertType(str, Enum):
    PROCESS = "process"
    INTERPRET = "interpret"
    PAYMENT = "payment"
    EXPLORATORY = "exploratory"
    NEW_EXPERT = "new_expert"  # 新增
```

2. 在 `prompts/` 中添加对应的系统提示词
3. 在 `graph.py` 中添加条件分支逻辑
4. 更新 `router_node` 中的路由规则

### 修改 Graph 流程

**添加条件分支：**

```python
from typing import Literal

def should_condition(state: GraphState) -> Literal["node_a", "node_b"]:
    """根据状态决定下一个节点"""
    if condition:
        return "node_a"
    return "node_b"

workflow.add_conditional_edges(
    "current_node",
    should_condition,
    {
        "node_a": "node_a",
        "node_b": "node_b",
    },
)
```

**修改节点顺序：**

直接在 `build_graph()` 中调整 `workflow.add_edge()` 的顺序。

### 编写测试

测试文件位于 `tests/` 目录，使用 pytest + pytest-asyncio。

**单元测试模板：**

```python
import pytest
from unittest.mock import patch, MagicMock

from nodes.new_node import new_node

class TestNewNode:
    @pytest.mark.asyncio
    async def test_basic_functionality(self):
        """测试基本功能"""
        # 准备测试数据
        state = GraphState(
            order_id="test_order",
            history=[{"from_user": True, "text": "test", "is_easy": False}],
            messages=[],
        )

        # Mock 依赖
        with patch("nodes.new_node.external_dependency") as mock_dep:
            mock_dep.return_value = "mock_value"

            # 执行
            result = await new_node(state)

            # 验证
            assert result["output_field"] == expected_value
```

**运行测试：**

```bash
# 运行所有测试
poetry run pytest tests/ -v

# 运行特定测试文件
poetry run pytest tests/test_user_intent_clf.py -v

# 运行测试并检查覆盖率
poetry run pytest tests/ --cov
```

---

## API 接口

### POST /api/v1/advisor/reply

完整顾问回复接口，执行完整的 LangGraph 工作流。

**请求格式：**

```json
{
    "order_id": "string",
    "star_name": "Luna",
    "product": "genescope",
    "order_duration_ts_ms": 160000,
    "last_rush_ts_ms": 0,
    "summary": "{}",
    "history": [
        {
            "from_user": true,
            "text": "Will he come back?",
            "is_easy": false
        }
    ],
    "log_id": "optional_request_id"
}
```

**响应格式：**

```json
{
    "log_id": "request_id",
    "final_response": "顾问的完整回复",
    "selected_expert": "process",
    "selected_skills": ["skill1", "skill2"],
    "model_info": "gpt-4o",
    "duration_ms": 1500,
    "check_passed": true,
    "check_errors": []
}
```

### GET /api/v1/health

健康检查接口。

**响应：**

```json
{
    "status": "healthy",
    "version": "0.1.0"
}
```

---

## 快速启动

### 环境配置

```bash
# 安装依赖
poetry install

# 配置环境变量
cp .env.example .env
# 编辑 .env 设置 API_KEY 等
```

### 启动服务

```bash
# 启动 FastAPI 服务
poetry run python api/main.py 8000

# 或使用 uvicorn
poetry run uvicorn api.main:app --host 0.0.0.0 --port 8000
```

### 开发模式

```bash
# 运行测试
poetry run pytest tests/ -v

# 代码检查
poetry run ruff check .
```

---

## 最佳实践

### 代码规范

1. **遵循 KISS 原则**：保持代码简洁，避免过度设计
2. **单一职责**：每个节点只做一件事
3. **错误处理**：所有外部调用都要有 try-except 和降级策略
4. **日志记录**：关键节点添加结构化日志
5. **类型提示**：函数签名必须有完整的类型注解

### 日志规范

使用 `logging.info()` 或 `logging.error()`，并添加结构化 extra 字段：

```python
logging.info(
    "Event description",
    extra={
        "event": "event_name",
        "field1": value1,
        "field2": value2,
    },
)
```

### 状态管理

1. **不要在节点间传递大量数据**：只传递必要的状态字段
2. **避免状态膨胀**：定期清理不需要的历史数据
3. **缓存策略**：使用 StateCache 避免重复计算

---

## 项目约定

### 文件命名

- **Python 文件**：snake_case（如 `user_intent_clf.py`）
- **配置文件**：snake_case（如 `api_config/settings.py`）
- **测试文件**：`test_<module_name>.py`

### 代码风格

- 使用 ruff 进行代码检查
- 行长度限制：100 字符
- 遵循 PEP 8 规范
- 中文注释和文档

### Git 提交

- 使用 conventional commit 格式
- feat: 新功能
- fix: 修复 bug
- refactor: 重构
- docs: 文档更新
- test: 测试相关
