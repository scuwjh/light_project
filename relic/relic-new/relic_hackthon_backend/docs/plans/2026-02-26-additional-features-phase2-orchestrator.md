# 附加功能系统实施计划 - Phase 2: 调度器集成

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将附加功能识别集成到调度器中，让Stage Manager能够识别文物提议使用附加功能的意图

**Architecture:** 扩展Stage Manager的prompt和NextSpeakerPredictor的解析逻辑，支持识别附加功能请求

**Tech Stack:** Python 3.11+, LLM prompt engineering

**前置条件:** Phase 1 已完成

---

## Task 1: 扩展 Stage Manager Prompt

**Files:**
- Modify: `src/relic_backend/prompts/stage_manager.py`

**Step 1: 导入附加功能模块**

在 `src/relic_backend/prompts/stage_manager.py` 顶部添加导入：

```python
from relic_backend.orchestrator.additional_features import get_stage_manager_features_text
```

**Step 2: 扩展 prompt 模板**

在 `build_stage_manager_messages` 函数中，找到 system prompt 构建部分，在邀请识别指令后添加附加功能识别指令：

```python
## 附加功能识别
如果当前对话中文物提及想要使用某个附加功能（如"要不要我用生成打卡照功能给你拍一张？"），
请在 additional_feature 字段中说明：
- feature_id: 功能ID（如 life_snapshot）
- feature_name: 功能名称
- initiator_name: 发起者文物名称
- reason: 为什么要使用这个功能（简短说明）
- params: 需要的参数（通常为空对象 {{}}）

{get_stage_manager_features_text()}

如果没有提及附加功能，additional_feature 字段留空（null）。

注意：只有当文物明确提议使用功能时才识别，不要过度解读。
```

**Step 3: 更新 response format**

在 `stage_manager_response_format` 函数中，扩展 JSON schema：

```python
def stage_manager_response_format() -> dict:
    """Stage Manager 响应格式定义"""
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "stage_manager_decision",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "should_continue": {"type": "boolean"},
                    "next_speaker_id": {"type": ["string", "null"]},
                    "reason": {"type": "string"},
                    "invitation": {
                        "type": ["object", "null"],
                        "properties": {
                            "inviter_name": {"type": "string"},
                            "target_relic_name": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                        "required": ["inviter_name", "target_relic_name", "reason"],
                        "additionalProperties": False,
                    },
                    "additional_feature": {
                        "type": ["object", "null"],
                        "properties": {
                            "feature_id": {"type": "string"},
                            "feature_name": {"type": "string"},
                            "initiator_name": {"type": "string"},
                            "reason": {"type": "string"},
                            "params": {"type": "object"},
                        },
                        "required": ["feature_id", "feature_name", "initiator_name", "reason", "params"],
                        "additionalProperties": False,
                    },
                },
                "required": ["should_continue", "reason"],
                "additionalProperties": False,
            },
        },
    }
```

**Step 4: 验证语法**

```bash
poetry run python -c "from relic_backend.prompts.stage_manager import build_stage_manager_messages, stage_manager_response_format; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 5: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/prompts/stage_manager.py
```

Expected: 无错误或警告

**Step 6: 提交 prompt 扩展**

```bash
git add src/relic_backend/prompts/stage_manager.py
git commit -m "feat(prompts): 扩展Stage Manager支持附加功能识别"
```

---

## Task 2: 扩展 NextSpeakerPredictor 解析逻辑

**Files:**
- Modify: `src/relic_backend/orchestrator/next_speaker_predictor.py`

**Step 1: 导入附加功能模块**

在 `src/relic_backend/orchestrator/next_speaker_predictor.py` 顶部添加导入：

```python
from relic_backend.orchestrator.additional_features import ADDITIONAL_FEATURES
from relic_backend.orchestrator.policies import AdditionalFeatureRequest
```

**Step 2: 在 _predict_by_stage_manager 方法中添加解析逻辑**

在 `_predict_by_stage_manager` 方法中，找到邀请意图解析部分（约150-178行），在其后添加附加功能解析：

```python
        # 解析附加功能请求
        additional_feature_request = None
        additional_feature_data = payload.get("additional_feature")
        if isinstance(additional_feature_data, dict):
            feature_id = additional_feature_data.get("feature_id")
            if feature_id and feature_id in ADDITIONAL_FEATURES:
                initiator_name = additional_feature_data.get("initiator_name")
                # 从 context 获取 initiator_id
                initiator_id = None
                metadata = context.get("candidate_agents_metadata", [])
                for item in metadata:
                    if isinstance(item, dict) and item.get("name") == initiator_name:
                        initiator_id = item.get("relic_id")
                        break

                additional_feature_request = AdditionalFeatureRequest(
                    feature_id=feature_id,
                    feature_name=additional_feature_data.get("feature_name", ""),
                    initiator_id=initiator_id,
                    initiator_name=initiator_name,
                    params=additional_feature_data.get("params", {}),
                    reason=additional_feature_data.get("reason", ""),
                )
                logger.info(
                    "predictor stage manager additional_feature detected: feature_id=%s initiator=%s reason=%s",
                    feature_id,
                    initiator_name,
                    additional_feature_data.get("reason", ""),
                )
```

**Step 3: 更新 Decision 返回**

修改 `return Decision.agent(...)` 调用，添加 `additional_feature_request` 参数：

```python
        return Decision.agent(
            next_speaker_id,
            confidence=0.9,
            reason=reason,
            invitation=invitation,
            additional_feature_request=additional_feature_request,
        )
```

**Step 4: 更新 Decision.agent 静态方法**

在 `src/relic_backend/orchestrator/policies.py` 中，找到 `Decision.agent` 方法，添加参数：

```python
    @staticmethod
    def agent(
        target_id: str,
        confidence: float,
        reason: str,
        invitation: InvitationIntent | None = None,
        additional_feature_request: AdditionalFeatureRequest | None = None,
    ) -> Decision:
        return Decision(
            mode="agent",
            target_id=target_id,
            confidence=confidence,
            reason=reason,
            invitation=invitation,
            additional_feature_request=additional_feature_request,
        )
```

**Step 5: 验证语法**

```bash
poetry run python -c "from relic_backend.orchestrator.next_speaker_predictor import NextSpeakerPredictor; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 6: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/orchestrator/next_speaker_predictor.py src/relic_backend/orchestrator/policies.py
```

Expected: 无错误或警告

**Step 7: 提交调度器扩展**

```bash
git add src/relic_backend/orchestrator/next_speaker_predictor.py src/relic_backend/orchestrator/policies.py
git commit -m "feat(orchestrator): 支持识别附加功能请求意图"
```

---

## Task 3: 扩展文物Agent Prompt

**Files:**
- Modify: `src/relic_backend/prompts/single_chat.py` (如果存在)
- Modify: `src/relic_backend/prompts/group_chat.py` (如果存在)

**Step 1: 查找 prompt 构建位置**

```bash
rg "system.*prompt|def.*build.*prompt" src/relic_backend/prompts/ --type py
```

**Step 2: 导入附加功能模块**

在相关 prompt 文件中添加导入：

```python
from relic_backend.orchestrator.additional_features import get_features_prompt_text
```

**Step 3: 在 system prompt 中注入功能列表**

找到构建文物Agent system prompt的位置，添加功能列表：

```python
system_prompt = f"""
你是 {relic_name}，{personality}

{get_features_prompt_text()}

[其他原有内容...]
"""
```

**Step 4: 验证语法**

```bash
poetry run python -c "from relic_backend.prompts import *; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 5: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/prompts/
```

Expected: 无错误或警告

**Step 6: 提交 prompt 扩展**

```bash
git add src/relic_backend/prompts/
git commit -m "feat(prompts): 在文物Agent prompt中注入附加功能列表"
```

---

## Phase 2 完成检查清单

- [x] 扩展 Stage Manager prompt 支持附加功能识别
- [x] 更新 response format 包含 additional_feature 字段
- [x] 扩展 NextSpeakerPredictor 解析附加功能请求
- [x] 更新 Decision.agent 方法签名
- [x] 在文物Agent prompt中注入功能列表
- [x] 所有代码通过 ruff 检查

## 下一步

继续 Phase 3: 服务层集成 (`2026-02-26-additional-features-phase3-services.md`)
