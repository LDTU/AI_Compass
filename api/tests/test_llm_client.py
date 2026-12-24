"""Adapter API kiểu OpenAI, chạy với máy chủ giả trong bộ nhớ."""

import json

import httpx
import pytest

from app.core.llm_client import LLMError, OpenAICompatibleClient, make_llm

ASK = {"component": "analyzer", "system": "S", "user": "U", "max_tokens": 50, "timeout_s": 1.0}
USAGE = {"prompt_tokens": 100, "completion_tokens": 7, "prompt_tokens_details": {"cached_tokens": 64}}


def client(handler, **kw):
    llm = OpenAICompatibleClient({"analyzer": "m1"}, base_url="https://llm.test/v1", api_key="k", **kw)
    llm._http = httpx.AsyncClient(
        base_url=llm._http.base_url, headers=llm._http.headers, transport=httpx.MockTransport(handler)
    )
    return llm


def reply(content, finish="stop"):
    return httpx.Response(
        200, json={"choices": [{"message": {"content": content}, "finish_reason": finish}], "usage": USAGE}
    )


async def test_json_call_sends_schema_and_reads_usage():
    seen = []

    def handler(request):
        seen.append(request)
        return reply('{"a":1}')

    result = await client(handler).complete_json(schema={"type": "object"}, **ASK)
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "https://llm.test/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer k"
    assert body["response_format"]["json_schema"] == {"name": "analyzer", "strict": True, "schema": {"type": "object"}}
    assert body["chat_template_kwargs"] == {"enable_thinking": False} and body["temperature"] == 0
    assert result.text == '{"a":1}'
    assert (result.usage.tokens_in, result.usage.tokens_out, result.usage.cached_in) == (100, 7, 64)


async def test_thinking_parameter_is_left_out_when_not_disabled():
    def handler(request):
        assert not {"chat_template_kwargs", "temperature"} & json.loads(request.content).keys()
        return reply("{}")

    await client(handler, disable_thinking=False).complete_json(schema={}, **ASK)


@pytest.mark.parametrize(
    ("response", "status"),
    [
        (httpx.Response(429, json={"error": {}}), "error"),
        (httpx.Response(200, text="<html>"), "error"),
        (httpx.Response(200, json={"choices": []}), "error"),
        (reply('{"a":', "length"), "error"),
        (reply("", "content_filter"), "refused"),
    ],
)
async def test_bad_answers_become_llm_error(response, status):
    with pytest.raises(LLMError) as caught:
        await client(lambda _: response).complete_json(schema={}, **ASK)
    assert caught.value.status == status and caught.value.usage.status == "error"


async def test_timeout_is_reported_as_timeout():
    def handler(request):
        raise httpx.ReadTimeout("chậm", request=request)

    with pytest.raises(TimeoutError):
        await client(handler).complete_json(schema={}, **ASK)


def sse(*events):
    return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n")


async def test_stream_yields_text_and_final_usage():
    def handler(request):
        assert json.loads(request.content)["stream_options"] == {"include_usage": True}
        return sse(
            {"choices": [{"delta": {"role": "assistant"}, "finish_reason": None}]},
            {"choices": [{"delta": {"content": "Bơ "}, "finish_reason": None}]},
            {"choices": [{"delta": {"content": "nghe nè"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": USAGE},
        )

    usages = []
    parts = [p async for p in client(handler).stream_text(on_usage=usages.append, **ASK)]
    assert parts == ["Bơ ", "nghe nè"] and [u.tokens_out for u in usages] == [7]


async def test_stream_error_reports_usage_once_then_raises():
    usages = []
    with pytest.raises(LLMError):
        _ = [p async for p in client(lambda _: httpx.Response(429)).stream_text(on_usage=usages.append, **ASK)]
    assert [u.status for u in usages] == ["error"]


def test_missing_url_or_key_fails_at_startup():
    with pytest.raises(RuntimeError, match="LLM_BASE_URL"):
        make_llm("openai_compatible", {})
