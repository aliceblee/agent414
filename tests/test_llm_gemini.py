"""Tests for the Gemini client (``common/llm.py``).

No network is used. The client is exercised through an ``httpx.MockTransport``,
so these tests pin down exactly what happens on a refusal, a malformed body or a
timeout.
"""

from __future__ import annotations

import json

import httpx

from common import llm

MODEL = "gemini-3.8-flash"


def client_with(handler, **kwargs) -> llm.GeminiClient:
    return llm.GeminiClient(
        "test-key",
        model=MODEL,
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def ok_body(text):
    return {
        "candidates": [
            {"content": {"parts": [{"text": text}], "role": "model"}, "finishReason": "STOP"}
        ]
    }


# -- construction -----------------------------------------------------------


def test_from_env_returns_none_without_a_key():
    assert llm.GeminiClient.from_env({}) is None
    assert llm.GeminiClient.from_env({"GEMINI_API_KEY": ""}) is None
    assert llm.GeminiClient.from_env({"GEMINI_API_KEY": "   "}) is None


def test_from_env_reads_the_documented_variable_and_the_alias():
    primary = llm.GeminiClient.from_env({"GEMINI_API_KEY": "abc"})
    assert primary is not None and primary.api_key == "abc"
    assert primary.model == llm.DEFAULT_MODEL == MODEL
    alias = llm.GeminiClient.from_env({"GOOGLE_API_KEY": "xyz"})
    assert alias is not None and alias.api_key == "xyz"


def test_from_env_allows_overriding_model_and_base_url():
    client = llm.GeminiClient.from_env(
        {"GEMINI_API_KEY": "k", "GEMINI_MODEL": "other", "GEMINI_BASE_URL": "http://x/v1"}
    )
    assert client is not None
    assert client.model == "other"
    assert client.base_url == "http://x/v1"


def test_configured_reflects_the_key():
    assert llm.GeminiClient("k").configured is True
    assert llm.GeminiClient("").configured is False


# -- the request ------------------------------------------------------------


def test_it_posts_to_the_documented_endpoint_with_the_key_in_the_query():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["method"] = request.method
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=ok_body("hello"))

    result = client_with(handler).generate("say hi", system="be brief", temperature=0.5)

    assert result == "hello"
    assert seen["method"] == "POST"
    assert f"/models/{MODEL}:generateContent" in seen["url"]
    assert "key=test-key" in seen["url"]
    assert seen["body"]["contents"][0]["parts"][0]["text"] == "say hi"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "be brief"
    assert seen["body"]["generationConfig"]["temperature"] == 0.5


def test_no_system_instruction_when_none_is_given():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=ok_body("ok"))

    client_with(handler).generate("hi")
    assert "systemInstruction" not in seen["body"]


# -- failure handling: generate must never raise ----------------------------


def test_a_non_200_response_is_not_an_error():
    for status in (400, 401, 403, 429, 500, 503):
        client = client_with(lambda _r, s=status: httpx.Response(s, json={}))
        assert client.generate("hi") is None


def test_a_transport_error_is_not_an_error():
    def handler(_request):
        raise httpx.ConnectTimeout("too slow")

    assert client_with(handler).generate("hi") is None


def test_a_blocked_prompt_yields_nothing():
    body = {"promptFeedback": {"blockReason": "SAFETY"}}
    assert client_with(lambda _r: httpx.Response(200, json=body)).generate("hi") is None


def test_malformed_bodies_yield_nothing():
    bodies = [
        {},
        {"candidates": []},
        {"candidates": [{}]},
        {"candidates": [{"content": {}}]},
        {"candidates": [{"content": {"parts": []}}]},
        {"candidates": [{"content": {"parts": [{"text": "   "}]}}]},
        {"candidates": "nope"},
    ]
    for body in bodies:
        assert llm.GeminiClient.parse(body) is None, body


def test_parse_joins_parts_and_strips_quotes():
    body = {"candidates": [{"content": {"parts": [{"text": '"hi '}, {"text": 'there"'}]}}]}
    assert llm.GeminiClient.parse(body) == "hi there"


def test_an_unconfigured_client_never_calls_out():
    def handler(_request):  # pragma: no cover - must not be reached
        raise AssertionError("no request should be made without a key")

    blank = llm.GeminiClient("", transport=httpx.MockTransport(handler))
    assert blank.generate("hi") is None
    assert llm.GeminiClient("").generate("hi") is None


def test_empty_prompts_are_refused_before_any_request():
    def handler(_request):  # pragma: no cover - must not be reached
        raise AssertionError("no request should be made for an empty prompt")

    assert client_with(handler).generate("") is None
    assert client_with(handler).generate("   ") is None
    assert client_with(handler).generate(None) is None
