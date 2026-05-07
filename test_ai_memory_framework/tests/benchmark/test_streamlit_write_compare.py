from __future__ import annotations

from src.write_compare_demo import MemoryItem
from streamlit_write_compare import build_memory_item_diff_html, build_memory_item_markdown


def test_build_memory_item_markdown_truncates_to_500_chars_by_default() -> None:
    item = MemoryItem(
        title="ADD",
        content="a" * 520,
        previous_content=None,
        kind="event_memory",
        raw={},
    )

    markdown = build_memory_item_markdown(item, truncate=500, show_full=False)

    assert len(markdown.split(": ", 1)[1]) == 500


def test_build_memory_item_markdown_returns_full_text_when_enabled() -> None:
    item = MemoryItem(
        title="ADD",
        content="b" * 520,
        previous_content=None,
        kind="event_memory",
        raw={},
    )

    markdown = build_memory_item_markdown(item, truncate=500, show_full=True)

    assert len(markdown.split(": ", 1)[1]) == 520


def test_build_memory_item_markdown_keeps_before_after_for_update() -> None:
    item = MemoryItem(
        title="UPDATE",
        content="after-text",
        previous_content="before-text",
        kind="event_memory",
        raw={},
    )

    markdown = build_memory_item_markdown(item, truncate=500, show_full=False)

    assert "before: before-text" in markdown
    assert "after: after-text" in markdown


def test_build_memory_item_diff_html_highlights_inserted_and_deleted_tokens() -> None:
    item = MemoryItem(
        title="UPDATE",
        content="Name is Banita",
        previous_content="Name was Banita",
        kind="event_memory",
        raw={},
    )

    html = build_memory_item_diff_html(item, truncate=500, show_full=False)

    assert "diff-panel" in html
    assert "diff-add" in html
    assert "diff-remove" in html
    assert "before" in html
    assert "after" in html
