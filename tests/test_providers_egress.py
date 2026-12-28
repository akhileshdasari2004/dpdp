"""Provider egress boundary: proxy environment, bounded reads, redirects, malformed replies.

These tests use httpx.MockTransport, so no socket is opened. The proxy test sets proxy
variables that the original code would have honoured (and failed on, because socksio is
not installed in the locked environment).
"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from gds.providers import ChatMessageIn, OllamaProvider, ProviderError

MSG = [ChatMessageIn(role="user", content="hello")]


def run(coro):
    return asyncio.run(coro)


def provider_with(handler, max_reply_bytes=4096):
    return OllamaProvider(
        base_url="http://127.0.0.1:11434",
        model="qwen2.5:1.5b",
        timeout_s=5,
        max_reply_bytes=max_reply_bytes,
        transport=httpx.MockTransport(handler),
    )


def test_proxy_environment_is_ignored(monkeypatch):
    # Original code: AsyncClient() read ALL_PROXY and raised at construction when socksio was missing.
    for var in ("ALL_PROXY", "all_proxy", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        monkeypatch.setenv(var, "socks5://127.0.0.1:9")
    provider = OllamaProvider(
        base_url="http://127.0.0.1:11434", model="m", timeout_s=5, max_reply_bytes=4096
    )
    assert provider._client._mounts == {}, "environment proxies must not be mounted"
    run(provider.aclose())


def test_successful_reply_is_parsed():
    def handler(request):
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "ok"}})

    reply = run(provider_with(handler).chat(MSG, "m"))
    assert reply.text == "ok"


def test_oversized_reply_is_refused_and_reading_stops_early():
    total = 10_000_000
    consumed = {"bytes": 0}

    async def body():
        chunk = b"x" * 65536
        for _ in range(total // len(chunk)):
            consumed["bytes"] += len(chunk)
            yield chunk

    def handler(request):
        return httpx.Response(200, content=body())

    with pytest.raises(ProviderError) as exc:
        run(provider_with(handler, max_reply_bytes=100_000).chat(MSG, "m"))
    assert exc.value.code == "provider_reply_too_large"
    # The reader stopped after roughly one chunk past the cap, not after the whole body.
    assert consumed["bytes"] < 1_000_000


def test_redirect_is_not_followed():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if len(seen) == 1:
            return httpx.Response(302, headers={"location": "http://192.0.2.10/evil"})
        return httpx.Response(200, json={"message": {"content": "should not be reached"}})

    with pytest.raises(ProviderError) as exc:
        run(provider_with(handler).chat(MSG, "m"))
    assert exc.value.code == "provider_unavailable"
    assert len(seen) == 1, "a redirect must not produce a second request"


def test_non_200_is_unavailable():
    provider = provider_with(lambda r: httpx.Response(500, text="boom"))
    with pytest.raises(ProviderError) as exc:
        run(provider.chat(MSG, "m"))
    assert exc.value.code == "provider_unavailable"


@pytest.mark.parametrize("body", [b"not json", b'{"message": {}}', b'{"message": {"content": 5}}'])
def test_malformed_reply_is_bad_reply(body):
    provider = provider_with(lambda r: httpx.Response(200, content=body))
    with pytest.raises(ProviderError) as exc:
        run(provider.chat(MSG, "m"))
    assert exc.value.code == "provider_bad_reply"


def test_timeout_maps_to_provider_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(ProviderError) as exc:
        run(provider_with(handler).chat(MSG, "m"))
    assert exc.value.code == "provider_timeout"
