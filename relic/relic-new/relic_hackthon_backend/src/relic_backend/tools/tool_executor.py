from __future__ import annotations

from urllib.parse import quote_plus


class ToolExecutionError(RuntimeError):
    pass


class ToolExecutor:
    def execute(self, tool_id: str, params: dict[str, object]) -> dict[str, str]:
        if tool_id == "t_image_gen":
            prompt = str(params.get("prompt", "文物复原"))
            encoded = quote_plus(prompt)
            return {
                "url": f"https://example.com/generated/{encoded}.png",
                "caption": "复原图生成完毕",
            }

        if tool_id == "t_history_trace":
            keyword = str(params.get("prompt", "文物出土位置"))
            encoded = quote_plus(keyword)
            return {
                "url": f"https://example.com/map/{encoded}",
                "caption": "历史流转路径已生成",
            }

        raise ToolExecutionError(f"Unsupported tool: {tool_id}")
