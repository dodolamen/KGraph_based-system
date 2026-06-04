# ============================================================
# LLM Client — single point for all LLM API calls
# ============================================================
import logging
import threading
import time
from typing import Any, Dict, List, Optional

import requests

from ..config.settings import get_settings

logger = logging.getLogger(__name__)


class RateLimiter:
    """Thread-safe rate limiter for API calls."""

    def __init__(self, max_per_minute: int = 30):
        self._max_per_minute = max_per_minute
        self._min_interval = 60.0 / max_per_minute
        self._lock = threading.Lock()
        self._last_call_time = 0.0

    def wait(self):
        with self._lock:
            elapsed = time.time() - self._last_call_time
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed)
            self._last_call_time = time.time()


class LLMClient:
    """Unified LLM API client.

    All LLM interactions flow through this class.
    Supports DeepSeek API (OpenAI-compatible).
    """

    def __init__(self, rate_limit: int = 30):
        settings = get_settings()
        self._api_key = settings.llm_api_key
        self._model = settings.llm_model
        self._base_url = settings.llm_base_url.rstrip("/")
        self._max_tokens = settings.llm_max_tokens
        self._temperature = settings.llm_temperature
        self._max_retries = settings.llm_max_retries
        self._rate_limiter = RateLimiter(max_per_minute=rate_limit)

    @property
    def url(self) -> str:
        return f"{self._base_url}/chat/completions"

    @property
    def headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def chat(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """Send a chat completion request. Returns the response text."""
        if system_prompt:
            full_messages = [{"role": "system", "content": system_prompt}] + messages
        else:
            full_messages = messages

        payload = {
            "model": self._model,
            "messages": full_messages,
            "max_tokens": max_tokens or self._max_tokens,
            "temperature": temperature if temperature is not None else self._temperature,
        }

        for attempt in range(self._max_retries):
            try:
                self._rate_limiter.wait()
                response = requests.post(
                    self.url,
                    headers=self.headers,
                    json=payload,
                    timeout=120,
                )
                if response.status_code == 200:
                    data = response.json()
                    return data["choices"][0]["message"]["content"]
                elif response.status_code == 429:
                    wait_time = 2 ** attempt
                    logger.warning(f"Rate limited (429), retrying in {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    logger.error(f"LLM API error {response.status_code}: {response.text[:200]}")
                    if attempt < self._max_retries - 1:
                        time.sleep(1)
                    else:
                        raise RuntimeError(f"LLM API failed: {response.status_code}")
            except requests.RequestException as e:
                logger.error(f"Request error (attempt {attempt + 1}): {e}")
                if attempt < self._max_retries - 1:
                    time.sleep(1)
                else:
                    raise

        raise RuntimeError("Max retries exceeded")

    def structured_extraction(
        self,
        prompt: str,
        json_schema: Dict[str, Any],
    ) -> str:
        """Extract structured data with JSON schema response format.

        Uses the json_schema response_format when available.
        """
        messages = [{"role": "user", "content": prompt}]
        payload = {
            "model": self._model,
            "messages": messages,
            "max_tokens": self._max_tokens,
            "temperature": 0.0,
            "response_format": {
                "type": "json_schema",
                "json_schema": json_schema,
            },
        }

        for attempt in range(self._max_retries):
            try:
                self._rate_limiter.wait()
                response = requests.post(
                    self.url,
                    headers=self.headers,
                    json=payload,
                    timeout=120,
                )
                if response.status_code == 200:
                    data = response.json()
                    return data["choices"][0]["message"]["content"]
                elif response.status_code == 429:
                    time.sleep(2 ** attempt)
                else:
                    if attempt < self._max_retries - 1:
                        time.sleep(1)
                    else:
                        raise RuntimeError(f"LLM API failed: {response.status_code}")
            except requests.RequestException as e:
                logger.error(f"Request error: {e}")
                if attempt < self._max_retries - 1:
                    time.sleep(1)
                else:
                    raise

        raise RuntimeError("Max retries exceeded")
