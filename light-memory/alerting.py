import asyncio
import json
import logging
import threading
import time
import traceback
from dataclasses import dataclass, field
from hashlib import md5

import httpx

from config import conf, get_alerting_conf


logger = logging.getLogger(__name__)


@dataclass
class AlertInfo:
    """缓存中的单条报警信息。"""

    first_time: float
    last_time: float
    count: int
    message: str
    title: str
    scope_keys: set[str] = field(default_factory=set)


class AlertManager:
    """飞书告警发送器，内置首发立即发送和窗口聚合。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._alerts: dict[str, AlertInfo] = {}
        self._sent_keys: set[str] = set()
        self._background_task: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    async def startup(self) -> None:
        """启动聚合告警后台任务。"""
        if not self.is_enabled():
            return
        self._loop = asyncio.get_running_loop()
        if self._background_task is None or self._background_task.done():
            self._background_task = asyncio.create_task(self._background_loop())
            logger.info("alert background task started")

    async def shutdown(self) -> None:
        """停止后台任务并尽量冲刷剩余聚合告警。"""
        task = self._background_task
        self._background_task = None
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        self._loop = None

    def is_enabled(self) -> bool:
        alerting_conf = get_alerting_conf()
        return bool(alerting_conf and alerting_conf.enabled)

    def emit(
        self,
        *,
        title: str,
        message: str,
        dedupe_key: str | None = None,
        scope_key: str | None = None,
    ) -> bool:
        """从任意线程发出一条报警事件。"""
        alerting_conf = get_alerting_conf()
        if alerting_conf is None or not alerting_conf.enabled:
            return False

        alert_key = self._build_alert_key(title=title, dedupe_key=dedupe_key, message=message)
        now = time.time()
        should_send_immediately = False
        scope_keys = {scope_key} if scope_key else set()

        with self._lock:
            if alert_key not in self._alerts:
                self._alerts[alert_key] = AlertInfo(
                    first_time=now,
                    last_time=now,
                    count=1,
                    message=message,
                    title=title,
                    scope_keys=scope_keys,
                )
                should_send_immediately = alerting_conf.send_immediately
                if should_send_immediately:
                    self._sent_keys.add(alert_key)
            else:
                alert_info = self._alerts[alert_key]
                alert_info.last_time = now
                alert_info.count += 1
                alert_info.scope_keys.update(scope_keys)

        if should_send_immediately:
            self._schedule_send(message=message, title=title)
        return should_send_immediately

    def emit_exception(
        self,
        *,
        title: str,
        exc: BaseException,
        dedupe_key: str,
        scope_key: str | None = None,
        context: dict[str, object] | None = None,
        include_traceback: bool = True,
    ) -> bool:
        """构造标准异常告警消息并发出。"""
        message = self._build_exception_message(
            exc=exc,
            context=context,
            include_traceback=include_traceback,
        )
        return self.emit(title=title, message=message, dedupe_key=dedupe_key, scope_key=scope_key)

    def build_mem0_error_callback(self):
        """返回给 light-mem0 使用的同步报警回调。"""

        def _callback(*, title: str, message: str, dedupe_key: str, scope_key: str | None = None) -> None:
            self.emit(title=title, message=message, dedupe_key=dedupe_key, scope_key=scope_key)

        return _callback

    def _build_alert_key(self, *, title: str, dedupe_key: str | None, message: str) -> str:
        raw_key = dedupe_key or message
        payload = f"{title}|{raw_key}"
        return md5(payload.encode("utf-8")).hexdigest()[:16]

    def _build_exception_message(
        self,
        *,
        exc: BaseException,
        context: dict[str, object] | None,
        include_traceback: bool,
    ) -> str:
        lines = [
            f"runtime_key: {conf.runtime.runtime_key}",
            f"error_type: {type(exc).__name__}",
            f"error: {exc}",
        ]
        if context:
            for key, value in context.items():
                lines.append(f"{key}: {value}")
        if include_traceback:
            lines.append("traceback:")
            lines.append(traceback.format_exc())
        return "\n".join(lines)

    def _schedule_send(self, *, message: str, title: str) -> None:
        if self._loop is None:
            logger.warning("alert loop is not ready, skip send title=%s", title)
            return

        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None

        if current_loop is self._loop:
            asyncio.create_task(self._send_fs_notify(message=message, title=title))
            return

        future = asyncio.run_coroutine_threadsafe(self._send_fs_notify(message=message, title=title), self._loop)
        future.add_done_callback(self._log_send_failure)

    def _log_send_failure(self, future) -> None:
        try:
            future.result()
        except Exception:
            logger.exception("send alert failed in background future")

    def _normalize_markdown_content(self, message: str) -> str:
        """兼容字面量换行符，避免飞书把 `\\n` 当普通字符展示。"""
        return message.replace("\\n", "\n")

    async def _send_fs_notify(self, *, message: str, title: str) -> None:
        alerting_conf = get_alerting_conf()
        if alerting_conf is None or not alerting_conf.enabled:
            return

        data = {
            "token": alerting_conf.fs_token,
            "title": f"[{alerting_conf.title_prefix}-{conf.runtime.runtime_key}] {title}",
            # 业务决策点：上游异常消息有时会把换行拼成字面量 `\\n`，
            # 这里统一归一化，保证飞书侧看到的是多行内容而不是转义字符。
            "content_md": self._normalize_markdown_content(message),
            "color": "red",
        }
        try:
            async with httpx.AsyncClient(timeout=alerting_conf.http_timeout_seconds, verify=False) as client:
                await client.post(
                    url="https://feishu.light-do.com/robot/markdown",
                    content=json.dumps(data),
                )
        except Exception:
            logger.exception("send feishu notify failed title=%s", title)

    async def _process_accumulated_alerts(self) -> None:
        alerting_conf = get_alerting_conf()
        if alerting_conf is None or not alerting_conf.enabled:
            return

        now = time.time()
        to_send: list[tuple[str, str]] = []
        expired_keys: list[str] = []

        with self._lock:
            for alert_key, alert_info in list(self._alerts.items()):
                if now - alert_info.first_time < alerting_conf.window_duration_seconds:
                    continue

                should_send = False
                if alerting_conf.send_immediately:
                    should_send = alert_info.count > 1 and alert_key in self._sent_keys
                else:
                    should_send = alert_info.count >= 1

                if should_send:
                    scope_lines = "\n".join(sorted(alert_info.scope_keys)) if alert_info.scope_keys else "未知"
                    accumulated_message = (
                        "累计报警统计:\n"
                        f"原始消息: {alert_info.message}\n"
                        f"首次时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(alert_info.first_time))}\n"
                        f"最后时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(alert_info.last_time))}\n"
                        f"累计次数: {alert_info.count}\n"
                        f"涉及标识: {scope_lines}\n"
                        f"时间窗口: {alerting_conf.window_duration_seconds}秒"
                    )
                    to_send.append((accumulated_message, f"{alert_info.title}[累计]"))

                expired_keys.append(alert_key)

            for alert_key in expired_keys:
                self._alerts.pop(alert_key, None)
                self._sent_keys.discard(alert_key)

        for message, title in to_send:
            await self._send_fs_notify(message=message, title=title)

    async def _background_loop(self) -> None:
        try:
            while True:
                await self._process_accumulated_alerts()
                await asyncio.sleep(10)
        except asyncio.CancelledError:
            await self._process_accumulated_alerts()
            raise
        except Exception:
            logger.exception("alert background loop failed")


alert_manager = AlertManager()
