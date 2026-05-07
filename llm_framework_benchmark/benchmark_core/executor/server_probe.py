import time
from urllib.parse import urlparse

import requests


def parse_models_response(payload: dict) -> list[dict]:
    data = payload.get("data", [])
    if not isinstance(data, list):
        raise ValueError("Invalid /v1/models response payload")
    return data


def _build_root_url(server_base_url: str) -> str:
    if server_base_url.endswith("/v1"):
        return server_base_url[: -len("/v1")]
    if server_base_url.endswith("/v1/"):
        return server_base_url[: -len("/v1/")]
    parsed = urlparse(server_base_url)
    return f"{parsed.scheme}://{parsed.netloc}"


def wait_for_health(
    server_base_url: str, timeout_seconds: int = 300, poll_interval_seconds: float = 2.0
) -> None:
    root_url = _build_root_url(server_base_url)
    health_url = f"{root_url}/health"
    deadline = time.monotonic() + timeout_seconds
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        try:
            response = requests.get(health_url, timeout=10)
            if response.status_code == 200:
                return
        except requests.RequestException as exc:
            last_error = exc
        time.sleep(poll_interval_seconds)

    raise TimeoutError(f"Server health check timed out: {health_url}") from last_error


def fetch_models(server_base_url: str) -> list[dict]:
    response = requests.get(f"{server_base_url}/models", timeout=30)
    response.raise_for_status()
    return parse_models_response(response.json())
