import httpx
from typing import Dict, Any, Optional
from app.core.config import settings


class LLMService:
    """OpenAI-compatible LLM API service"""

    def __init__(self):
        self.api_base = settings.OPENAI_API_BASE
        self.api_key = settings.OPENAI_API_KEY
        self.timeout = settings.LLM_TIMEOUT

    async def call_llm(
        self,
        prompt: str,
        model: str = "gpt-4",
        temperature: float = 0.0,
        top_p: float = 1.0,
        max_tokens: int = 2000,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Call OpenAI-compatible API

        Args:
            prompt: The prompt to send
            model: Model name
            temperature: Sampling temperature
            top_p: Nucleus sampling parameter
            max_tokens: Maximum tokens to generate
            **kwargs: Additional parameters

        Returns:
            {
                "output": "string",
                "usage": {"prompt_tokens": int, "completion_tokens": int},
                "model": "string"
            }
        """
        headers = {
            "Content-Type": "application/json"
        }

        # Only add Authorization header if API key is present
        if self.api_key and self.api_key.strip():
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "top_p": top_p,
            "max_tokens": max_tokens,
            **kwargs
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                # Remove trailing slash from api_base to avoid double slashes
                api_base = self.api_base.rstrip('/')
                response = await client.post(
                    f"{api_base}/chat/completions",
                    headers=headers,
                    json=payload
                )
                response.raise_for_status()
                data = response.json()

                return {
                    "output": data["choices"][0]["message"]["content"],
                    "usage": data.get("usage", {}),
                    "model": data.get("model", model)
                }
            except httpx.HTTPError as e:
                raise Exception(f"LLM API error: {str(e)}")
            except KeyError as e:
                raise Exception(f"Unexpected LLM API response format: {str(e)}")
