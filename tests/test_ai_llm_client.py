"""Tests for the Gemini wrapper's retry and error handling. No network calls are made."""

from types import SimpleNamespace

import pytest

pytest.importorskip("google.genai")
from google.genai import errors  # noqa: E402

from pawpal_ai import llm_client  # noqa: E402
from pawpal_ai.llm_client import GeminiClient, LLMError, make_default_client  # noqa: E402


class FakeModels:
    """Stands in for client.models: raises the queued errors, then returns the text."""

    def __init__(self, failures, text='{"tasks": []}'):
        self.failures = list(failures)
        self.text = text
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return SimpleNamespace(text=self.text)


def make_client(models):
    sleeps = []
    client = GeminiClient(api_key="test-key", sleep=sleeps.append)
    client._client = SimpleNamespace(models=models)
    return client, sleeps


def api_error(code):
    return errors.APIError(code, {"error": {"message": "x", "status": "TEST"}})


def test_returns_text_on_success():
    client, sleeps = make_client(FakeModels([]))
    assert client.generate_json("hi") == '{"tasks": []}'
    assert sleeps == []


def test_rate_limit_is_retried_with_backoff_then_succeeds():
    models = FakeModels([api_error(429), api_error(503)])
    client, sleeps = make_client(models)
    assert client.generate_json("hi") == '{"tasks": []}'
    assert models.calls == 3
    assert sleeps == [2.0, 4.0]


def test_gives_up_after_max_attempts():
    models = FakeModels([api_error(500)] * 5)
    client, _ = make_client(models)
    with pytest.raises(LLMError, match="HTTP 500"):
        client.generate_json("hi")
    assert models.calls == llm_client.MAX_ATTEMPTS


def test_client_errors_other_than_429_are_not_retried():
    models = FakeModels([api_error(400)])
    client, sleeps = make_client(models)
    with pytest.raises(LLMError, match="HTTP 400"):
        client.generate_json("hi")
    assert models.calls == 1 and sleeps == []


def test_network_error_becomes_llm_error():
    client, _ = make_client(FakeModels([TimeoutError("slow")]))
    with pytest.raises(LLMError, match="TimeoutError"):
        client.generate_json("hi")


def test_empty_response_is_an_error():
    client, _ = make_client(FakeModels([], text="  "))
    with pytest.raises(LLMError, match="empty"):
        client.generate_json("hi")


@pytest.mark.parametrize("value", ["", "your_api_key_here"])
def test_missing_or_placeholder_key_means_offline(monkeypatch, value):
    monkeypatch.setenv("GEMINI_API_KEY", value)
    assert make_default_client() is None


def daily_quota_error():
    details = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota exceeded", "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}
    return errors.APIError(429, details)


def test_daily_quota_is_not_retried():
    """Found when the free tier's 20 requests/day ran out: every request retried 3 times for nothing."""
    models = FakeModels([daily_quota_error()])
    client, sleeps = make_client(models)
    with pytest.raises(LLMError, match="HTTP 429"):
        client.generate_json("hi")
    assert models.calls == 1 and sleeps == []
