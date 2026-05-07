from __future__ import annotations

import os
from pathlib import Path


ROOT_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _strip_wrapping_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def read_env_file(path: Path | None = None) -> dict[str, str]:
    env_file = path or ROOT_ENV_FILE
    values: dict[str, str] = {}
    if not env_file.exists():
        return values
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = _strip_wrapping_quotes(value.strip())
    return values


def load_root_env(path: Path | None = None) -> dict[str, str]:
    loaded: dict[str, str] = {}
    for key, value in read_env_file(path).items():
        if key in os.environ:
            continue
        os.environ[key] = value
        loaded[key] = value
    return loaded
