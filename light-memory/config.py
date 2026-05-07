import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_CONF_FILE = PROJECT_ROOT / "configs" / "light_memory.dev.toml"


class TimelineProductConf(BaseModel):
    """单个产品的 timeline 配置。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    fact_threshold: int = Field(ge=0)


class TimelineConf(BaseModel):
    """timeline 模块的强类型配置。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    db_path: str | None = None
    store: "TimelineStoreConf | None" = None
    summary_prompt_file: str
    default_fact_threshold: int = Field(ge=0)
    fact_fetch_limit: int = Field(default=1000, ge=1)
    products: dict[str, TimelineProductConf] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_store(self) -> "TimelineConf":
        if not self.enabled:
            return self

        store = self.store
        provider = "sqlite" if store is None else store.provider
        if provider == "sqlite":
            sqlite_db_path = None
            if store is not None and store.sqlite is not None:
                sqlite_db_path = store.sqlite.db_path
            if not sqlite_db_path and not self.db_path:
                raise ValueError("timeline.store.provider=sqlite 时必须配置 timeline.db_path 或 timeline.store.sqlite.db_path。")
        elif provider == "mysql":
            if store is None or store.mysql is None:
                raise ValueError("timeline.store.provider=mysql 时必须配置 timeline.store.mysql。")
        return self


class TimelineSQLiteStoreConf(BaseModel):
    model_config = ConfigDict(extra="forbid")

    db_path: str | None = None


class MySQLStoreConf(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host_master: str
    host_slave: str
    username: str
    password: str
    db_name: str
    pool_size: int = Field(default=2, ge=1)
    port: int = 3306


class TimelineStoreConf(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = "sqlite"
    sqlite: TimelineSQLiteStoreConf = Field(default_factory=TimelineSQLiteStoreConf)
    mysql: MySQLStoreConf | None = None

    @model_validator(mode="after")
    def _validate_provider(self) -> "TimelineStoreConf":
        provider = (self.provider or "").strip().lower()
        if provider not in {"sqlite", "mysql"}:
            raise ValueError("timeline.store.provider 仅支持 sqlite/mysql。")
        self.provider = provider
        if provider == "mysql" and self.mysql is None:
            raise ValueError("timeline.store.provider=mysql 时必须配置 timeline.store.mysql。")
        return self


class AlertingConf(BaseModel):
    """异常告警配置。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    fs_token: str | None = None
    window_duration_seconds: int = Field(default=60, ge=1)
    send_immediately: bool = True
    http_timeout_seconds: float = Field(default=10.0, gt=0)
    title_prefix: str = "light_memory"

    @model_validator(mode="after")
    def _validate_enabled_token(self) -> "AlertingConf":
        if self.enabled and not (self.fs_token or "").strip():
            raise ValueError("alerting.enabled=true 时必须配置 alerting.fs_token。")
        return self


class DebugReplayConf(BaseModel):
    """调试回放版本存储配置。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False


class HighlightApiConf(BaseModel):
    """关键词提取服务配置。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    base_url: str = "http://127.0.0.1:8060"
    timeout_seconds: float = Field(default=10.0, gt=0)


@dataclass(frozen=True)
class AppConfig:
    """应用配置容器, 兼容现有 namespace 读取方式, 同时暴露强类型配置。"""

    raw: dict[str, Any]
    namespace: Any
    timeline: TimelineConf | None = field(default=None)
    alerting: AlertingConf | None = field(default=None)
    debug_replay: DebugReplayConf | None = field(default=None)
    highlight_api: HighlightApiConf | None = field(default=None)


def _normalize_conf_file() -> Path:
    raw_path = os.environ.get("CONF_FILE") or str(DEFAULT_CONF_FILE)
    conf_path = Path(raw_path).expanduser()
    if not conf_path.is_absolute():
        conf_path = (Path.cwd() / conf_path).resolve()
    return conf_path


CONF_FILE = _normalize_conf_file()
def _to_namespace(value: Any) -> Any:
    if isinstance(value, dict):
        return SimpleNamespace(**{key: _to_namespace(item) for key, item in value.items()})
    if isinstance(value, list):
        return [_to_namespace(item) for item in value]
    return value


def _get_nested(raw_value: dict[str, Any], dotted_key: str) -> Any:
    current: Any = raw_value
    for part in dotted_key.split("."):
        if not isinstance(current, dict) or part not in current:
            raise KeyError(dotted_key)
        current = current[part]
    return current


def _load_raw_conf() -> dict[str, Any]:
    if not CONF_FILE.exists():
        raise FileNotFoundError(f"CONF_FILE 不存在: {CONF_FILE}")

    with CONF_FILE.open("rb") as fp:
        raw_value = tomllib.load(fp)

    required_fields = [
        "server.host",
        "server.port",
        "server.log_level",
        "runtime.runtime_key",
        "prompts.fact_prompt_file",
        "prompts.update_prompt_file",
        "mem0.vector_store.provider",
        "mem0.vector_store.config.collection_name",
        "mem0.vector_store.config.embedding_model_dims",
        "mem0.llm.provider",
        "mem0.llm.config.api_key",
        "mem0.llm.config.model",
        "mem0.llm.config.openai_base_url",
        "mem0.embedder.provider",
        "mem0.embedder.config.api_key",
        "mem0.embedder.config.model",
        "mem0.embedder.config.openai_base_url",
        "mem0.embedder.config.embedding_dims",
    ]

    history_provider = "sqlite"
    try:
        history_provider = str(_get_nested(raw_value, "mem0.history_store.provider") or "sqlite").strip().lower()
    except KeyError:
        history_provider = "sqlite"

    if history_provider == "sqlite":
        sqlite_path_exists = True
        try:
            sqlite_path_exists = bool(_get_nested(raw_value, "mem0.history_store.sqlite.db_path"))
        except KeyError:
            sqlite_path_exists = False
        if not sqlite_path_exists:
            required_fields.append("mem0.history_db_path")
    elif history_provider == "mysql":
        required_fields.extend(
            [
                "mem0.history_store.mysql.host_master",
                "mem0.history_store.mysql.host_slave",
                "mem0.history_store.mysql.port",
                "mem0.history_store.mysql.username",
                "mem0.history_store.mysql.password",
                "mem0.history_store.mysql.db_name",
                "mem0.history_store.mysql.pool_size",
            ]
        )
    else:
        raise ValueError("mem0.history_store.provider 仅支持 sqlite/mysql。")
    for key in required_fields:
        _get_nested(raw_value, key)

    return raw_value


raw_conf = _load_raw_conf()


def _load_timeline_conf(raw_value: dict[str, Any]) -> TimelineConf | None:
    timeline_raw = raw_value.get("timeline")
    if timeline_raw is None:
        return None
    return TimelineConf.model_validate(timeline_raw)


def _load_alerting_conf(raw_value: dict[str, Any]) -> AlertingConf | None:
    alerting_raw = raw_value.get("alerting")
    if alerting_raw is None:
        return None
    return AlertingConf.model_validate(alerting_raw)


def _load_debug_replay_conf(raw_value: dict[str, Any]) -> DebugReplayConf | None:
    debug_replay_raw = raw_value.get("debug_replay")
    if debug_replay_raw is None:
        return None
    return DebugReplayConf.model_validate(debug_replay_raw)


def _load_highlight_api_conf(raw_value: dict[str, Any]) -> HighlightApiConf | None:
    highlight_api_raw = raw_value.get("highlight_api")
    if highlight_api_raw is None:
        return None
    return HighlightApiConf.model_validate(highlight_api_raw)


app_conf = AppConfig(
    raw=raw_conf,
    namespace=_to_namespace(raw_conf),
    timeline=_load_timeline_conf(raw_conf),
    alerting=_load_alerting_conf(raw_conf),
    debug_replay=_load_debug_replay_conf(raw_conf),
    highlight_api=_load_highlight_api_conf(raw_conf),
)
conf = app_conf.namespace


def resolve_conf_path(path_value: str | None) -> Path | None:
    if path_value is None or path_value == "":
        return None
    path = Path(path_value).expanduser()
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


def get_timeline_conf() -> TimelineConf | None:
    return app_conf.timeline


def get_timeline_product_conf(product: str) -> TimelineProductConf | None:
    timeline_conf = get_timeline_conf()
    if timeline_conf is None:
        return None
    return timeline_conf.products.get(product)


def get_alerting_conf() -> AlertingConf | None:
    return app_conf.alerting


def get_debug_replay_conf() -> DebugReplayConf | None:
    return app_conf.debug_replay


def get_highlight_api_conf() -> HighlightApiConf | None:
    return app_conf.highlight_api
