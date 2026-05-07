from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Callable

import streamlit as st


ROOT_DIR = Path(__file__).resolve().parent
SELF_FILE = Path(__file__).resolve()
PAGE_FILE_GLOB = "streamlit_*.py"
TITLE_TOKEN_MAP = {
    "ai": "AI",
    "llm": "LLM",
    "mem0": "Mem0",
}


def build_page_title(file_path: Path) -> str:
    """构造页面标题。

    参数:
        file_path: Streamlit 页面脚本路径。
    返回:
        适合展示在导航栏中的标题。
    """

    stem = file_path.stem.removeprefix("streamlit_")
    title_parts: list[str] = []
    for part in stem.split("_"):
        normalized_part = part.strip().lower()
        if not normalized_part:
            continue
        title_parts.append(TITLE_TOKEN_MAP.get(normalized_part, normalized_part.capitalize()))
    return " ".join(title_parts) or file_path.stem


def load_page_callable(file_path: Path) -> Callable[[], None]:
    """加载页面主函数。

    参数:
        file_path: Streamlit 页面脚本路径。
    返回:
        页面对应的 `main()` 可调用对象。
    """

    module_name = f"_streamlit_page_{file_path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载页面模块: {file_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)

    # 特殊逻辑原因：现有页面统一通过 `if __name__ == "__main__": main()` 触发，
    # 聚合入口直接复用 `main()`，避免依赖 Streamlit 对脚本 `__name__` 的执行细节。
    page_main = getattr(module, "main", None)
    if not callable(page_main):
        raise AttributeError(f"页面缺少可调用的 main(): {file_path}")
    return page_main


def discover_streamlit_pages() -> list[st.Page]:
    """发现并构造当前目录下的 Streamlit 页面。

    参数:
        无。
    返回:
        可直接传给 `st.navigation()` 的页面列表。
    """

    pages: list[st.Page] = []
    for file_path in sorted(ROOT_DIR.glob(PAGE_FILE_GLOB)):
        if file_path.resolve() == SELF_FILE:
            continue
        pages.append(
            st.Page(
                load_page_callable(file_path),
                title=build_page_title(file_path),
                url_path=file_path.stem.removeprefix("streamlit_"),
            )
        )
    return pages


def main() -> None:
    """启动统一 Streamlit 导航入口。

    参数:
        无。
    返回:
        无。
    """

    pages = discover_streamlit_pages()
    if not pages:
        st.error(f"当前目录 {ROOT_DIR} 下没有可用的 streamlit 页面。")
        return

    navigation = st.navigation(pages, position="sidebar", expanded=True)
    navigation.run()


if __name__ == "__main__":
    main()
