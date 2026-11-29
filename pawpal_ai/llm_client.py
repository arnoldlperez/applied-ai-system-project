"""Thin wrapper around the Gemini API that returns raw JSON text.

The planner only depends on the small LLMClient protocol below, so tests can pass a
fake client and the app can run with no API key at all.
"""

import logging
import os
import time
from typing import Protocol

logger = logging.getLogger(__name__)

# Flash Lite: the free tier allows 500 requests/day and 15/min, as opposed to 20/day
# and 5/min for 3.6 Flash. It passed the same 9/9 evaluation (see README).
DEFAULT_MODEL = "gemini-3.5-flash-lite"
REQUEST_TIMEOUT_MS = 30_000
TEMPERATURE = 0.2  # low, so suggestions stay close to the retrieved guidelines
MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 2.0  # waits 2s, then 4s
RATE_LIMITED = 429


class LLMError(RuntimeError):
    """Raised when the model call fails or returns nothing usable."""


class LLMClient(Protocol):
    """Anything with generate_json(prompt) -> str can act as the planner's model."""

    name: str

    def generate_json(self, prompt: str) -> str: ...


class GeminiClient:
    """Calls Gemini with JSON output mode and a request timeout."""

    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, sleep=time.sleep) -> None:
        # Imported here so the rest of the app (and the tests) work without the SDK installed.
        from google import genai
        from google.genai import errors, types

        self._types = types
        self._api_error = errors.APIError
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS))
        self._sleep = sleep  # injectable so tests don't actually wait
        self.model = model
        self.name = f"Gemini ({model})"

    def generate_json(self, prompt: str) -> str:
        """Send the prompt and return the response text, or raise LLMError.

        Rate limits (429) and server errors (5xx) are retried with backoff; anything
        else fails immediately so the planner can fall back.
        """
        config = self._types.GenerateContentConfig(temperature=TEMPERATURE, response_mime_type="application/json")
        for attempt in range(1, MAX_ATTEMPTS + 1):
            started = time.perf_counter()
            try:
                response = self._client.models.generate_content(model=self.model, contents=prompt, config=config)
                break
            except self._api_error as error:
                code = getattr(error, "code", None)
                transient = (code == RATE_LIMITED and not _is_daily_quota(error)) or (
                    isinstance(code, int) and code >= 500
                )
                logger.warning("Gemini attempt %d/%d failed: HTTP %s %s", attempt, MAX_ATTEMPTS, code,
                               getattr(error, "status", ""))
                if not transient or attempt == MAX_ATTEMPTS:
                    raise LLMError(f"Gemini request failed (HTTP {code})") from error
                self._sleep(RETRY_BACKOFF_SECONDS * attempt)
            except Exception as error:  # timeouts and network errors from the HTTP layer
                raise LLMError(f"Gemini request failed: {type(error).__name__}") from error
        logger.info("Gemini call finished in %.2fs (attempt %d)", time.perf_counter() - started, attempt)

        text = (response.text or "").strip()
        if not text:
            raise LLMError("Gemini returned an empty response")
        return text


def _is_daily_quota(error: Exception) -> bool:
    """True if a 429 came from the per-day quota, which a retry seconds later can't fix.

    Google's error details name the quota, e.g. "GenerateRequestsPerDayPerProjectPerModel-FreeTier".
    Retrying those only made the owner wait about 6 seconds longer before the fallback.
    """
    return "PerDay" in str(getattr(error, "details", ""))


def make_default_client() -> GeminiClient | None:
    """Build a Gemini client from GEMINI_API_KEY, or return None to use the offline fallback."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_api_key_here":
        logger.warning("GEMINI_API_KEY is not set; the AI planner will use the offline fallback")
        return None
    return GeminiClient(api_key=api_key, model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL))
