"""
OpenAI LLM provider implementation using OpenRouter.

This provider uses OpenRouter API to access OpenAI models.
"""

from math import log
import os
import time
import json
import urllib.request
import urllib.parse
import urllib.error
import aiohttp
from typing import Optional
import asyncio
import random

from memory_layer.llm.protocol import LLMProvider, LLMError
from core.observation.logger import get_logger

logger = get_logger(__name__)


def _normalize_openai_base_url(base_url: str) -> str:
    """Normalize OpenAI-compatible base URLs.

    Some internal gateways expose a UI at the origin root and the API under `/v1`.
    If the configured URL has no path, append `/v1` so callers hit the API endpoint.
    """
    normalized = (base_url or "").rstrip("/")
    parsed = urllib.parse.urlparse(normalized)
    if parsed.scheme and parsed.netloc and parsed.path in ("", "/"):
        return f"{normalized}/v1"
    return normalized


def _cap_max_tokens_for_model(model: str, max_tokens: int | None) -> int | None:
    """Clamp max_tokens for known models to avoid provider-side 400 errors."""
    if max_tokens is None:
        return None
    model_name = (model or "").lower()
    # Internal gateway rejects gpt-4o-mini requests above 16384 completion tokens.
    if "gpt-4o-mini" in model_name and max_tokens > 16384:
        return 16384
    return max_tokens


class OpenAIProvider(LLMProvider):
    """
    OpenAI LLM provider using OpenRouter API.

    This provider uses OpenRouter to access OpenAI models with environment variable configuration.
    """

    def __init__(
        self,
        model: str = "gpt-4.1-mini",
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.3,
        max_tokens: int | None = 100 * 1024,
        enable_stats: bool = False,  # New: optional statistics feature, disabled by default
        **kwargs,
    ):
        """
        Initialize OpenAI provider.

        Args:
            model: Model name (e.g., "gpt-4o-mini", "gpt-4o")
            api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY env var)
            base_url: OpenRouter base URL (defaults to OpenRouter endpoint)
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            enable_stats: Enable usage statistics accumulation (default: False)
            **kwargs: Additional arguments (ignored for now)
        """
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.enable_stats = enable_stats  # New
        self.max_retries = max(1, int(os.getenv("LLM_REQUEST_MAX_RETRIES", "5")))
        self.request_timeout_sec = max(
            5, int(os.getenv("LLM_REQUEST_TIMEOUT_SEC", "600"))
        )

        # Use LLM_API_KEY and LLM_BASE_URL from environment
        # Strip trailing slash from base_url to avoid double slashes
        self.api_key = api_key or os.getenv("LLM_API_KEY") or os.getenv("OPENROUTER_API_KEY")
        configured_base_url = base_url or os.getenv("LLM_BASE_URL") or "https://openrouter.ai/api/v1"
        self.base_url = _normalize_openai_base_url(configured_base_url)
        if configured_base_url.rstrip("/") != self.base_url:
            logger.warning(
                "[OpenAI-%s] Normalized base_url from %s to %s",
                self.model,
                configured_base_url,
                self.base_url,
            )

        # New: optional per-call statistics (disabled by default, does not affect existing usage)
        if self.enable_stats:
            self.current_call_stats = None  # Store statistics for current call

    async def generate(
        self,
        prompt: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        extra_body: dict | None = None,
        response_format: dict | None = None,
    ) -> str:
        """
        Generate a response for the given prompt.

        Args:
            prompt: Input prompt
            temperature: Override temperature for this request
            max_tokens: Override max tokens for this request

        Returns:
            Generated response text

        Raises:
            LLMError: If generation fails
        """
        # Use time.perf_counter() for more precise time measurement
        start_time = time.perf_counter()
        # Prepare request data
        if os.getenv("LLM_OPENROUTER_PROVIDER", "default") != "default":
            provider_str = os.getenv('LLM_OPENROUTER_PROVIDER')
            provider_list = [p.strip() for p in provider_str.split(',')]
            openrouter_provider = {"order": provider_list, "allow_fallbacks": False}
        else:
            openrouter_provider = None
        # Prepare request data
        data = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature if temperature is not None else self.temperature,
            "provider": openrouter_provider,
            "response_format": response_format,
        }
        # print(data)
        # print(data["extra_body"])
        # Add max_tokens if specified
        effective_max_tokens = max_tokens if max_tokens is not None else self.max_tokens
        capped_max_tokens = _cap_max_tokens_for_model(self.model, effective_max_tokens)
        if effective_max_tokens != capped_max_tokens:
            logger.warning(
                "[OpenAI-%s] Capped max_tokens from %s to %s",
                self.model,
                effective_max_tokens,
                capped_max_tokens,
            )
        if capped_max_tokens is not None:
            data["max_tokens"] = capped_max_tokens

        # Use asynchronous aiohttp instead of synchronous urllib
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {self.api_key}',
        }
        logger.info(f"[OpenAI-{self.model}] Request URL: {self.base_url}/chat/completions")
        logger.info(f"[OpenAI-{self.model}] Request data: {data}")
        max_retries = self.max_retries
        for retry_num in range(max_retries):
            try:
                timeout = aiohttp.ClientTimeout(total=self.request_timeout_sec)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.post(
                        f"{self.base_url}/chat/completions", json=data, headers=headers
                    ) as response:
                        chunks = []
                        async for chunk in response.content.iter_any():
                            chunks.append(chunk)
                        test = b"".join(chunks).decode()
                        logger.info(f"[OpenAI-{self.model}] Response status: {response.status}")
                        logger.info(f"[OpenAI-{self.model}] Response text length: {len(test)}")
                        logger.info(f"[OpenAI-{self.model}] Response text (first 200): {test[:200]}")

                        # Handle 429 Too Many Requests - wait and retry
                        if response.status == 429:
                            wait_time = random.randint(30, 60)
                            logger.warning(f"429 Too Many Requests, waiting for {wait_time} seconds before retry")
                            await asyncio.sleep(wait_time)
                            continue  # Continue to next retry iteration

                        response_data = json.loads(test)
                        # print(response_data)
                        # Handle error responses
                        if response.status != 200:
                            error_msg = response_data.get('error', {}).get(
                                'message', f"HTTP {response.status}"
                            )
                            logger.error(
                                f"❌ [OpenAI-{self.model}] HTTP error {response.status}:"
                            )
                            logger.error(f"   💬 Error message: {error_msg}")
                            raise LLMError(f"HTTP Error {response.status}: {error_msg}")

                        # Use time.perf_counter() for more precise time measurement
                        end_time = time.perf_counter()

                        # Extract finish_reason
                        finish_reason = response_data.get('choices', [{}])[0].get(
                            'finish_reason', ''
                        )
                        if finish_reason == 'stop':
                            logger.debug(
                                f"[OpenAI-{self.model}] Finish reason: {finish_reason}"
                            )
                        else:
                            logger.warning(
                                f"[OpenAI-{self.model}] Finish reason: {finish_reason}"
                            )

                        # Extract token usage information
                        usage = response_data.get('usage', {})
                        prompt_tokens = usage.get('prompt_tokens', 0)
                        completion_tokens = usage.get('completion_tokens', 0)
                        total_tokens = usage.get('total_tokens', 0)

                        # Print detailed usage information

                        logger.debug(f"[OpenAI-{self.model}] API call completed:")
                        logger.debug(
                            f"[OpenAI-{self.model}] Duration: {end_time - start_time:.2f}s"
                        )
                        # If the duration is too long
                        if end_time - start_time > 30:
                            logger.warning(
                                f"[OpenAI-{self.model}] Duration too long: {end_time - start_time:.2f}s"
                            )
                        logger.debug(
                            f"[OpenAI-{self.model}] Prompt Tokens: {prompt_tokens:,}"
                        )
                        logger.debug(
                            f"[OpenAI-{self.model}] Completion Tokens: {completion_tokens:,}"
                        )
                        logger.debug(
                            f"[OpenAI-{self.model}] Total Tokens: {total_tokens:,}"
                        )

                        # New: record statistics for current call (if statistics enabled)
                        if self.enable_stats:
                            self.current_call_stats = {
                                'prompt_tokens': prompt_tokens,
                                'completion_tokens': completion_tokens,
                                'total_tokens': total_tokens,
                                'duration': end_time - start_time,
                                'timestamp': time.time(),
                            }

                        return response_data['choices'][0]['message']['content']

            except aiohttp.ClientError as e:
                error_time = time.perf_counter()
                logger.error("aiohttp.ClientError: %s", e)
                # logger.error(f"❌ [OpenAI-{self.model}] Request failed:")
                logger.error(f"   ⏱️  Duration: {error_time - start_time:.2f}s")
                logger.error(f"   💬 Error message: {str(e)}")
                logger.error(f"retry_num: {retry_num}")
                # raise LLMError(f"Request failed: {str(e)}")
                if retry_num == max_retries - 1:
                    raise LLMError(f"Request failed: {str(e)}")
            except Exception as e:
                error_time = time.perf_counter()
                logger.error("Exception: %s", e)
                logger.error(f"   ⏱️  Duration: {error_time - start_time:.2f}s")
                logger.error(f"   💬 Error message: {str(e)}")
                logger.error(f"retry_num: {retry_num}")
                if retry_num == max_retries - 1:
                    raise LLMError(f"Request failed: {str(e)}")

    async def test_connection(self) -> bool:
        """
        Test the connection to the OpenRouter API.

        Returns:
            True if connection successful, False otherwise
        """
        try:
            logger.info(f"🔗 [OpenAI-{self.model}] Testing API connection...")
            # Try a simple generation to test connection
            test_response = await self.generate("Hello", temperature=0.1)
            success = len(test_response) > 0
            if success:
                logger.info(f"✅ [OpenAI-{self.model}] API connection test succeeded")
            else:
                logger.error(
                    f"❌ [OpenAI-{self.model}] API connection test failed: Empty response"
                )
            return success
        except Exception as e:
            logger.error(f"❌ [OpenAI-{self.model}] API connection test failed: {e}")
            return False

    def get_current_call_stats(self) -> Optional[dict]:
        if self.enable_stats:
            return self.current_call_stats
        return None

    def __repr__(self) -> str:
        """String representation of the provider."""
        return f"OpenAIProvider(model={self.model}, base_url={self.base_url})"
