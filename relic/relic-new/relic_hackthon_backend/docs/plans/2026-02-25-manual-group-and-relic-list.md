# Manual Group And Relic List Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 新增“文物列表”与“手动建群”两个 API，并确保手动建群后的会话可复用现有 Agent 调度链路。

**Architecture:** 在 `sessions` 路由层新增两个 endpoint，`SessionService` 增加对应业务方法并尽量复用现有 `create_group_session`。文物列表通过 `CatalogRepository` + `SessionRepository` 汇总当前设备识别记录，手动建群通过可选 topic 与最小参数校验实现。

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy, pytest, Ruff

---

### Task 1: API 测试先行（RED）

**Files:**
- Modify: `tests/api/test_sessions_api.py`
- Modify: `tests/ws/test_ws_protocol.py`

**Step 1: Write the failing test**

- 新增 `GET /api/v1/sessions/relics` 测试，验证返回 `all_relics` 与 `identified_relics`。
- 新增 `POST /api/v1/sessions/manual_group` 测试，验证可创建群聊并返回成员列表。
- 新增 WS 跨层测试，验证手动建群后发送聊天消息可收到 `chat_stream` 且 `relic_id` 命中所选成员。

**Step 2: Run test to verify it fails**

Run: `poetry run pytest "tests/api/test_sessions_api.py::test_list_relics_includes_all_and_identified" "tests/api/test_sessions_api.py::test_create_manual_group_session" "tests/ws/test_ws_protocol.py::test_ws_manual_group_session_can_auto_dispatch" -v`
Expected: FAIL（路由或 schema 不存在）

### Task 2: 最小实现（GREEN）

**Files:**
- Modify: `src/relic_backend/domain/schemas/session.py`
- Modify: `src/relic_backend/services/session_service.py`
- Modify: `src/relic_backend/api/routes/sessions.py`

**Step 1: Add minimal implementation**

- 在 schema 中新增文物列表响应模型、手动建群请求模型。
- 在 service 中新增：
  - 文物列表查询（全部文物 + 当前设备识别文物）。
  - 手动建群能力（复用现有建群，`topic` 可选，默认按文物名拼接）。
- 在路由中新增 `/sessions/relics` 与 `/sessions/manual_group`。

**Step 2: Run tests to verify pass**

Run: `poetry run pytest "tests/api/test_sessions_api.py::test_list_relics_includes_all_and_identified" "tests/api/test_sessions_api.py::test_create_manual_group_session" "tests/ws/test_ws_protocol.py::test_ws_manual_group_session_can_auto_dispatch" -v`
Expected: PASS

### Task 3: 回归与静态检查

**Files:**
- Modify: `docs/开发接口对齐清单.md`

**Step 1: Update docs**

- 在接口对齐清单补充两个新 API。

**Step 2: Verify**

Run: `poetry run pytest "tests/api/test_sessions_api.py" "tests/ws/test_ws_protocol.py" -v`
Expected: PASS

Run: `poetry run ruff check "src" "tests"`
Expected: All checks passed
