# Memory Comparison Frontend Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个用于对照记忆召回效果的前端页面，左侧展示最近 CTX 与 query，右侧对比 8 个实验单元在不同 retrieval strategy 下的召回结果。

**Architecture:** 前端不直接调用 `mem0` 或 `EverMemOS`，而是只读取标准化 `ui_view_model.json`。页面按“控制栏 + 左侧上下文面板 + 右侧实验卡片网格 + 调试抽屉”组织，优先保证对照效率和错误态可见性。

**Tech Stack:** 前端单页应用（实现时选定具体框架，如 Vite + React + TypeScript）、本地 JSON 数据加载、CSS 组件化样式。

---

## Context Background

这份计划依赖前两份计划的结果：
- `conversation_splits.json`
- `retrieval_runs/<strategy>/<experiment_unit>.json`
- 后续生成的 `ui_view_model.json`

页面的目标不是做后台管理系统，而是做“人类可快速对照”的实验工作台。用户已经明确要求：
1. 左侧看最近约 23 句 CTX。
2. 当前 query 要高亮。
3. `user turn` 和 `assistant turn` 必须清晰区分。
4. 右侧要能对照 8 个实验单元。
5. 后续在对齐设计风格时，可以用浏览器直接展示布局示意图。

因此前端第一版重点是：
- 信息架构稳定
- 对照路径清晰
- 能处理空结果与失败态
- 不和底层框架耦合

## Scope and Dependencies

### In scope
- `ui_view_model.json` 的前端消费
- 控制栏与筛选
- CTX / query 面板
- 8 实验单元对照网格
- 调试抽屉
- 真实结果与 mock 数据双支持

### Out of scope
- 底层 retrieval 逻辑实现
- 后端服务化
- 自动评分看板

### Upstream dependency
- `Memory Retrieval Eval` 至少需要稳定输出 retrieval 结果协议
- 如果 `ui_view_model.json` 尚未完成，可先用 mock 数据启动前端骨架

---

## File Structure

### New files
- Create: `web/package.json`
- Create: `web/src/main.(ts|tsx)`
- Create: `web/src/App.(ts|tsx)`
- Create: `web/src/components/ControlBar.(ts|tsx)`
- Create: `web/src/components/ContextPanel.(ts|tsx)`
- Create: `web/src/components/ResultGrid.(ts|tsx)`
- Create: `web/src/components/ExperimentCard.(ts|tsx)`
- Create: `web/src/components/DebugDrawer.(ts|tsx)`
- Create: `web/src/types/ui-view-model.(ts|tsx)`
- Create: `web/src/data/loadViewModel.(ts|tsx)`
- Create: `web/src/data/mock-ui-view-model.json`
- Create: `web/src/styles/variables.css`
- Create: `web/src/styles/app.css`

### Existing files to integrate later
- Reference: `docs/superpowers/specs/2026-03-10-memory-eval-platform-design.md`
- Reference: generated `ui_view_model.json`

---

## Chunk 1: Frontend Skeleton and Mock Data

### Task 1: Scaffold frontend application and mock view model types

**Files:**
- Create: `web/package.json`
- Create: `web/src/main.(ts|tsx)`
- Create: `web/src/App.(ts|tsx)`
- Create: `web/src/types/ui-view-model.(ts|tsx)`
- Create: `web/src/data/mock-ui-view-model.json`

- [ ] **Step 1: Initialize the frontend package with a minimal dev/build setup**
- [ ] **Step 2: Define TypeScript types matching the agreed `ui_view_model.json` shape**
- [ ] **Step 3: Add a small mock data file with one query card and multiple experiment result slots**
- [ ] **Step 4: Run the frontend dev server and confirm the app boots with no runtime errors**
- [ ] **Step 5: Commit**

```bash
git add web
git commit -m "feat: scaffold memory comparison frontend"
```

### Task 2: Build page shell with control bar, context panel, and result grid

**Files:**
- Create: `web/src/components/ControlBar.(ts|tsx)`
- Create: `web/src/components/ContextPanel.(ts|tsx)`
- Create: `web/src/components/ResultGrid.(ts|tsx)`
- Modify: `web/src/App.(ts|tsx)`

- [ ] **Step 1: Render a top control bar area for conversation, query, strategy, and role selection**
- [ ] **Step 2: Render a left context panel that shows the recent CTX window and highlights current query**
- [ ] **Step 3: Render a right result grid area for the experiment cards**
- [ ] **Step 4: Run the frontend locally and verify the three-region layout is visible**
- [ ] **Step 5: Commit**

```bash
git add web/src/App.* web/src/components/ControlBar.* web/src/components/ContextPanel.* web/src/components/ResultGrid.*
git commit -m "feat: add comparison page shell"
```

### Task 3: Make role distinction explicit in the context panel

**Files:**
- Modify: `web/src/components/ContextPanel.(ts|tsx)`
- Create: `web/src/styles/variables.css`
- Create: `web/src/styles/app.css`

- [ ] **Step 1: Add visible role chips or color treatments for `user` and `assistant` turns**
- [ ] **Step 2: Ensure the active query turn has a stronger highlight than surrounding CTX**
- [ ] **Step 3: Verify readability on both desktop and narrow widths**
- [ ] **Step 4: Run the frontend and manually inspect the role styling**
- [ ] **Step 5: Commit**

```bash
git add web/src/components/ContextPanel.* web/src/styles
git commit -m "feat: distinguish user and assistant turns in context panel"
```

---

## Chunk 2: Experiment Cards and Debug Experience

### Task 4: Build experiment result cards for 8-unit comparison

**Files:**
- Create: `web/src/components/ExperimentCard.(ts|tsx)`
- Modify: `web/src/components/ResultGrid.(ts|tsx)`
- Modify: `web/src/data/mock-ui-view-model.json`

- [ ] **Step 1: Add a card component that renders framework, model, ingest mode, top results, and score**
- [ ] **Step 2: Group the grid by framework, then model, then `user_only / pair_slice`**
- [ ] **Step 3: Add empty-result and partial-result placeholders**
- [ ] **Step 4: Run the frontend and verify 8 experiment slots render consistently**
- [ ] **Step 5: Commit**

```bash
git add web/src/components/ExperimentCard.* web/src/components/ResultGrid.* web/src/data/mock-ui-view-model.json
git commit -m "feat: add experiment comparison cards"
```

### Task 5: Add debug drawer for payload and raw response inspection

**Files:**
- Create: `web/src/components/DebugDrawer.(ts|tsx)`
- Modify: `web/src/components/ExperimentCard.(ts|tsx)`

- [ ] **Step 1: Add a hidden-by-default debug drawer region to each card**
- [ ] **Step 2: Surface request payload, raw response, timing, and error details**
- [ ] **Step 3: Keep the debug drawer collapsed by default so the comparison grid stays readable**
- [ ] **Step 4: Run the frontend and verify the drawer opens without breaking layout**
- [ ] **Step 5: Commit**

```bash
git add web/src/components/DebugDrawer.* web/src/components/ExperimentCard.*
git commit -m "feat: add debug drawer to comparison cards"
```

---

## Chunk 3: Real Data Integration

### Task 6: Add `ui_view_model.json` loader

**Files:**
- Create: `web/src/data/loadViewModel.(ts|tsx)`
- Modify: `web/src/App.(ts|tsx)`

- [ ] **Step 1: Implement a loader that can read generated `ui_view_model.json` from a configurable path**
- [ ] **Step 2: Keep mock data as a fallback when generated data is missing**
- [ ] **Step 3: Add loading, missing-file, and invalid-schema states**
- [ ] **Step 4: Run the frontend and confirm it still works with mock data**
- [ ] **Step 5: Commit**

```bash
git add web/src/data/loadViewModel.* web/src/App.*
git commit -m "feat: add ui view model loader"
```

### Task 7: Verify frontend against real generated data

**Files:**
- Modify: `web/src/App.(ts|tsx)`
- Reference: generated `ui_view_model.json`

- [ ] **Step 1: Point the frontend at a real generated `ui_view_model.json` sample**
- [ ] **Step 2: Verify strategy switching updates cards and CTX panel together**
- [ ] **Step 3: Verify user/assistant query labels remain correct with real data**
- [ ] **Step 4: Verify empty recall, errors, and partial experiment matrices are visible and understandable**
- [ ] **Step 5: Commit**

```bash
git add web/src/App.*
git commit -m "feat: validate frontend with real experiment outputs"
```

---

## Execution Order

### Can start early
1. Task 1-5
- Frontend can start from mock data before retrieval is finished.

### Needs real data later
2. Task 6-7
- Real loader and integration depend on the retrieval pipeline producing stable output.

### Parallel notes
- UI shell and card design can be assigned to one agent.
- Debug drawer and real-data integration can be assigned to another agent after the shell is stable.

---

## Reviewer Focus

Review these points first:
1. 页面是否真的围绕“对照”组织，而不是普通后台表格。
2. `user turn` / `assistant turn` 是否一眼能区分。
3. 8 个实验单元是否按框架、模型、写入模式形成稳定阅读路径。
4. 空结果、错误结果、部分结果是否可见而且不误导。
5. 前端是否只依赖 `ui_view_model.json`，没有偷偷直接耦合底层框架。

---

Plan complete and saved to `docs/superpowers/plans/2026-03-10-memory-comparison-frontend.md`. Ready to execute?
