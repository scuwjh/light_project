from pathlib import Path


def test_dashboard_frontend_files_exist():
    expected_paths = [
        Path("bench_viz/src/api/dashboard.ts"),
        Path("bench_viz/src/types/dashboard.ts"),
        Path("bench_viz/src/pages/OverviewPage.tsx"),
        Path("bench_viz/src/pages/MatrixPage.tsx"),
        Path("bench_viz/src/pages/RunDetailPage.tsx"),
        Path("bench_viz/src/pages/ComparePage.tsx"),
        Path("bench_viz/src/components/overview/RecommendationCards.tsx"),
        Path("bench_viz/src/components/matrix/CaseHeatmap.tsx"),
        Path("bench_viz/src/components/run/RunSummaryPanel.tsx"),
        Path("bench_viz/src/components/compare/CompareFilterPanel.tsx"),
        Path("bench_viz/src/components/compare/MetricBarChart.tsx"),
        Path("bench_viz/src/components/compare/CaseDetailPanel.tsx"),
    ]

    for path in expected_paths:
        assert path.exists(), f"Missing frontend file: {path}"


def test_dashboard_app_reads_snapshot_api():
    content = Path("bench_viz/src/App.tsx").read_text(encoding="utf-8")

    assert "/api/snapshot" in content
    assert "OverviewPage" in content
    assert "MatrixPage" in content
    assert "RunDetailPage" in content
    assert "ComparePage" in content
    assert "event.key === 'compare'" in content
    assert "page: 'compare'" in content


def test_dashboard_api_client_includes_rescan_and_detail_endpoints():
    content = Path("bench_viz/src/api/dashboard.ts").read_text(encoding="utf-8")

    assert "/api/snapshot" in content
    assert "/api/rescan" in content
    assert "/api/matrix/" in content
    assert "/api/run/" in content


def test_dashboard_app_preserves_matrix_context_for_run_back_navigation():
    content = Path("bench_viz/src/App.tsx").read_text(encoding="utf-8")

    assert "lastMatrixId" in content
    assert "setLastMatrixId" in content
    assert "matrixId: lastMatrixId" in content


def test_dashboard_app_handles_menu_run_and_uses_default_targets():
    content = Path("bench_viz/src/App.tsx").read_text(encoding="utf-8")

    assert "event.key === 'run'" in content
    assert "getDefaultMatrixId" in content
    assert "getDefaultRunId" in content
    assert "const matrixId = getDefaultMatrixId(snapshot)" in content
    assert "const runId = getDefaultRunId(snapshot)" in content


def test_dashboard_frontend_avoids_known_antd_deprecated_patterns():
    app_content = Path("bench_viz/src/App.tsx").read_text(encoding="utf-8")
    overview_content = Path("bench_viz/src/pages/OverviewPage.tsx").read_text(
        encoding="utf-8"
    )
    run_detail_content = Path("bench_viz/src/pages/RunDetailPage.tsx").read_text(
        encoding="utf-8"
    )

    assert 'direction="vertical"' not in app_content
    assert 'direction="vertical"' not in overview_content
    deprecated_list_import = (
        "import { Card, Col, List, Progress, Row, Space, Table, Tag, Typography } "
        "from 'antd'"
    )

    assert deprecated_list_import not in overview_content
    assert "message=" not in run_detail_content


def test_dashboard_index_html_does_not_use_remote_favicon():
    content = Path("bench_viz/index.html").read_text(encoding="utf-8")

    assert "docs.vllm.ai" not in content
    assert 'href="/favicon.svg"' in content
    assert Path("bench_viz/public/favicon.svg").exists()


def test_compare_page_uses_snapshot_compare_dimensions():
    content = Path("bench_viz/src/pages/ComparePage.tsx").read_text(encoding="utf-8")

    assert "snapshot.compare.filters" in content
    assert "snapshot.compare.metrics" in content
    assert "URLSearchParams" in content
    assert "replaceState" in content
    assert "CompareFilterPanel" in content
    assert "MetricBarChart" in content
    assert "CaseDetailPanel" in content
    assert "short_label" in content
    assert "full_label" in content


def test_compare_filter_panel_expands_selects_by_default():
    content = Path("bench_viz/src/components/compare/CompareFilterPanel.tsx").read_text(
        encoding="utf-8"
    )

    assert content.count("style={{ width: '100%' }}") >= 8


def test_compare_page_supports_group_style_comparison():
    compare_page = Path("bench_viz/src/pages/ComparePage.tsx").read_text(
        encoding="utf-8"
    )
    filter_panel = Path(
        "bench_viz/src/components/compare/CompareFilterPanel.tsx"
    ).read_text(encoding="utf-8")
    metric_chart = Path(
        "bench_viz/src/components/compare/MetricBarChart.tsx"
    ).read_text(encoding="utf-8")

    assert "groupByDimension" in compare_page
    assert "buildGroupedCases" in compare_page
    assert "分组维度" in filter_panel
    assert "groupedCases" in metric_chart
    assert "groupLabel" in metric_chart


def test_compare_page_groups_filtered_results_instead_of_clearing_filters():
    compare_page = Path("bench_viz/src/pages/ComparePage.tsx").read_text(
        encoding="utf-8"
    )

    assert "clearSelectionForGroupDimension" not in compare_page
    assert "(groupByDimension === 'concurrency' ||" not in compare_page
    assert "(groupByDimension === 'dataset_name' ||" not in compare_page


def test_compare_page_supports_independent_model_filter_dimension():
    type_content = Path("bench_viz/src/types/dashboard.ts").read_text(encoding="utf-8")
    filter_panel = Path(
        "bench_viz/src/components/compare/CompareFilterPanel.tsx"
    ).read_text(encoding="utf-8")
    compare_page = Path("bench_viz/src/pages/ComparePage.tsx").read_text(
        encoding="utf-8"
    )

    assert "model_name" in type_content
    assert "model_names" in type_content
    assert "筛选模型" in filter_panel
    assert "model_name" in filter_panel
    assert "modelNames" in compare_page
