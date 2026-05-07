# Dashboard Visualization Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为当前交叉实验结果实现一套可读快照、可刷新扫描、可视化查看结论与证据的 dashboard MVP。

**Architecture:** 先用 Python 聚合层统一扫描 `outputs/` 里的 matrix 与 run 结果，生成单一快照文件；再提供一个极薄的本地 API 暴露快照和重扫能力；最后重构 `bench_viz` 读取这套 API，先完成结论首页、矩阵页和 run 详情页的 MVP。

**Tech Stack:** Python 3.12、pytest、aiohttp、React 19、Vite、TypeScript、Ant Design、@antv/g2

---

### Task 1: Dashboard Snapshot Schema

**Files:**
- Create: `benchmark_core/analysis/dashboard_snapshot.py`
- Create: `tests/analysis/test_dashboard_snapshot.py`

**Step 1: Write the failing test**

- 覆盖 matrix / run / overview / recommendation / risk tag 的最小快照结构。

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/analysis/test_dashboard_snapshot.py -q`
Expected: FAIL with missing module or missing function.

**Step 3: Write minimal implementation**

- 扫描 `outputs/matrix_runs/*` 与 `outputs/run_id_*`
- 标准化为 `meta / overview / matrices / cases / runs / dimensions`
- 补充推荐配置、风险配置、基础标签与排序

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/analysis/test_dashboard_snapshot.py -q`
Expected: PASS

### Task 2: Local Dashboard API

**Files:**
- Create: `dashboard_api/__init__.py`
- Create: `dashboard_api/main.py`
- Create: `tests/analysis/test_dashboard_api.py`

**Step 1: Write the failing test**

- 覆盖 `/api/snapshot`、`/api/rescan`、`/api/matrices`、`/api/matrix/{id}`、`/api/run/{id}` 的最小返回。

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/analysis/test_dashboard_api.py -q`
Expected: FAIL with missing module or route.

**Step 3: Write minimal implementation**

- 使用 `aiohttp.web`
- API 读取统一快照
- `rescan` 复用快照聚合逻辑

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/analysis/test_dashboard_api.py -q`
Expected: PASS

### Task 3: Frontend Dashboard MVP

**Files:**
- Modify: `bench_viz/src/App.tsx`
- Create: `bench_viz/src/api/dashboard.ts`
- Create: `bench_viz/src/types/dashboard.ts`
- Create: `bench_viz/src/pages/OverviewPage.tsx`
- Create: `bench_viz/src/pages/MatrixPage.tsx`
- Create: `bench_viz/src/pages/RunDetailPage.tsx`
- Create: `bench_viz/src/components/overview/RecommendationCards.tsx`
- Create: `bench_viz/src/components/matrix/CaseHeatmap.tsx`
- Create: `bench_viz/src/components/run/RunSummaryPanel.tsx`

**Step 1: Write the failing test**

- 覆盖首页读取 snapshot、矩阵页展示 case、run 详情页读取 run 数据的最小静态检查。

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/scripts/test_dashboard_frontend_docs.py -q`
Expected: FAIL with missing files or missing API usage.

**Step 3: Write minimal implementation**

- 以页面组织前端结构
- 默认读取 `/api/snapshot`
- 提供简单导航、结论卡片、热力图、run 详情

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/scripts/test_dashboard_frontend_docs.py -q`
Expected: PASS

### Task 4: Documentation And Verification

**Files:**
- Modify: `README.md`
- Modify: `HOW_TO_RUN.md`

**Step 1: Update docs**

- 增加 dashboard 的启动、重扫、前后端运行方式说明。

**Step 2: Run verification**

Run: `poetry run pytest tests/analysis/test_dashboard_snapshot.py tests/analysis/test_dashboard_api.py tests/scripts/test_dashboard_frontend_docs.py -q`
Expected: PASS

Run: `poetry run ruff check benchmark_core dashboard_api tests`
Expected: PASS

Run: `cd bench_viz && npm run build`
Expected: PASS
