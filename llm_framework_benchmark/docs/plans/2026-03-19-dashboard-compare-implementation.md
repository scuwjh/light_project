# Dashboard Compare Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为 dashboard 增加完整 case 粒度的 compare 页面，支持按实验维度筛选并自动生成多指标可交互柱状图。

**Architecture:** 先在快照层把完整 case 补充成可筛选的 compare 维度，再让前端基于统一快照渲染 Compare 页面。页面采用左侧固定筛选面板、顶部条件摘要、主内容多图表区域和点击后的全标签详情侧栏。

**Tech Stack:** Python 3.12、pytest、aiohttp、React 19、Vite、TypeScript、Ant Design、@antv/g2

---

### Task 1: Compare 快照维度

**Files:**
- Modify: `benchmark_core/analysis/dashboard_snapshot.py`
- Modify: `tests/analysis/test_dashboard_snapshot.py`

**Step 1: Write the failing test**

- 增加快照测试，覆盖：
  - `matrices` 新到旧排序
  - `runs` 新到旧排序
  - `cases[*]` 包含 compare 所需的筛选维度与短标签/全标签
  - `snapshot` 顶层包含 compare 维度列表

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/analysis/test_dashboard_snapshot.py -q`
Expected: FAIL with missing compare fields or wrong sort order.

**Step 3: Write minimal implementation**

- 解析 `run.json.server_config.resolved_args`
- 从 `plan_name`/`mode` 推导请求方式与并发
- 生成完整 case 的 compare filter 字段
- 生成 compare 可选维度聚合

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/analysis/test_dashboard_snapshot.py -q`
Expected: PASS

### Task 2: Compare 前端类型与页面骨架

**Files:**
- Modify: `bench_viz/src/types/dashboard.ts`
- Modify: `bench_viz/src/App.tsx`
- Create: `bench_viz/src/pages/ComparePage.tsx`
- Create: `bench_viz/src/components/compare/CompareFilterPanel.tsx`
- Create: `bench_viz/src/components/compare/MetricBarChart.tsx`
- Create: `bench_viz/src/components/compare/CaseDetailPanel.tsx`
- Modify: `bench_viz/src/App.css`
- Modify: `tests/scripts/test_dashboard_frontend_docs.py`

**Step 1: Write the failing test**

- 增加前端静态测试，覆盖：
  - `ComparePage` 文件存在
  - `App.tsx` 菜单包含 compare
  - compare 页面使用 snapshot compare 维度与多指标图表组件

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/scripts/test_dashboard_frontend_docs.py -q`
Expected: FAIL with missing page or missing compare references.

**Step 3: Write minimal implementation**

- 新增 `#/compare`
- 左侧固定筛选面板
- 顶部已选条件摘要
- 多指标柱状图区域
- 点击柱子后展示完整 case 详情与 run 跳转

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/scripts/test_dashboard_frontend_docs.py -q`
Expected: PASS

### Task 3: 图表交互与排序

**Files:**
- Modify: `bench_viz/src/pages/ComparePage.tsx`
- Modify: `bench_viz/src/components/compare/MetricBarChart.tsx`

**Step 1: Add chart behavior**

- 默认短标签横轴
- hover 展示全标签与关键指标
- 支持多指标多图自动生成
- 保持图表使用同一批筛选后的 case

**Step 2: Verify with build**

Run: `cd bench_viz && npm run build`
Expected: PASS

### Task 4: 文档与全量验证

**Files:**
- Modify: `README.md`
- Modify: `HOW_TO_RUN.md`

**Step 1: Update docs**

- 增加 compare 页说明
- 补充筛选维度与图表说明

**Step 2: Run full verification**

Run: `poetry run pytest tests/analysis/test_dashboard_snapshot.py tests/analysis/test_dashboard_api.py tests/scripts/test_dashboard_frontend_docs.py tests/scripts/test_script_docs.py -q`
Expected: PASS

Run: `poetry run ruff check benchmark_core dashboard_api tests`
Expected: PASS

Run: `cd bench_viz && npm run build`
Expected: PASS

Run: `playwright-cli` 复测首页、矩阵页、run 页、compare 页与菜单入口
Expected: 页面可打开，compare 筛选和多图表交互正常。
