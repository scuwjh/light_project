import json
from typing import Any


def parse_server_config_json(raw_server_config: str | None) -> dict[str, Any]:
    if not raw_server_config:
        return {}
    return json.loads(raw_server_config)
