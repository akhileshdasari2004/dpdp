import asyncio
import json

import httpx
import pytest

from gds.providers import ChatMessageIn, OllamaProvider, ProviderError


def _provider(handler, max_bytes=10_000):
    return OllamaProvider(
        "http://127.0.0.1:11434", "test-model", timeout_s=2, max_reply_bytes=max_bytes,
        transport=httpx.MockTransport(handler),
    )


def test_ollama_request_is_non_streaming_and_masked_input_only():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "ok <IBAN_CODE_1>"}})

    provider = _provider(handler)
    reply = asyncio.run(provider.chat([ChatMessageIn("user", "IBAN <IBAN_CODE_1>")], "gds-ollama"))
    assert reply.text == "ok <IBAN_CODE_1>"
    assert seen["stream"] is False and seen["model"] == "test-model"
    assert seen["messages"] == [{"role": "user", "content": "IBAN <IBAN_CODE_1>"}]


def test_ollama_error_mapping():
    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    def unavailable(request):
        return httpx.Response(500, text="boom")

    def too_big(request):
        return httpx.Response(200, json={"message": {"content": "x" * 50}})

    def bad(request):
        return httpx.Response(200, text="not json")

    for handler, code in [
        (timeout, "provider_timeout"),
        (unavailable, "provider_unavailable"),
        (too_big, "provider_reply_too_large"),
        (bad, "provider_bad_reply"),
    ]:
        provider = _provider(handler, max_bytes=20)
        with pytest.raises(ProviderError) as info:
            asyncio.run(provider.chat([ChatMessageIn("user", "hi")], "gds-ollama"))
        assert info.value.code == code
