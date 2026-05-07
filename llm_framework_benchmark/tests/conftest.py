"""Pytest shared fixtures for benchmark_core tests."""


def _ensure_project_root_on_sys_path() -> None:
    import pathlib
    import sys

    project_root = pathlib.Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_sys_path()
