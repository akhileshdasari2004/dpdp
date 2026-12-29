"""Provider adapters. The mock provider makes no network calls and is always labelled as mock."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

import httpx


class ProviderError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ChatMessageIn:
    role: str
    content: str


@dataclass(frozen=True)
class ProviderReply:
    text: str
    model: str


class Provider(Protocol):
    name: str

    async def chat(self, messages: list[ChatMessageIn], model: str) -> ProviderReply: ...


class MockProvider:
    """Deterministic and offline. It echoes the (masked) last user message so placeholders round-trip."""

    name = "mock"
    LABEL = "[MOCK PROVIDER, no model used] You wrote: "

    @classmethod
    def expected_reply(cls, messages: list[ChatMessageIn]) -> str:
        """The whole reply for these messages: the label and the last user message. The gateway compares with this."""
        return cls.LABEL + next((m.content for m in reversed(messages) if m.role == "user"), "")

    async def chat(self, messages: list[ChatMessageIn], model: str) -> ProviderReply:
        return ProviderReply(text=self.expected_reply(messages), model=model)


class OllamaProvider:
    """Calls a local Ollama server's /api/chat endpoint with streaming disabled."""

    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_s: float,
        max_reply_bytes: int,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.max_reply_bytes = max_reply_bytes
        # trust_env=False: ignore HTTP(S)_PROXY / ALL_PROXY from the environment. A proxy
        # would silently change where provider traffic goes. Redirects stay disabled
        # (httpx default), so a reply cannot send the request somewhere unapproved.
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout_s,
            transport=transport,
            trust_env=False,
            follow_redirects=False,
        )

    async def _read_bounded(self, response: httpx.Response) -> bytes:
        """Read the body in chunks and stop once the cap is exceeded, so an oversized reply is never fully buffered."""
        received = bytearray()
        async for chunk in response.aiter_bytes():
            received.extend(chunk)
            if len(received) > self.max_reply_bytes:
                raise ProviderError("provider_reply_too_large")
        return bytes(received)

    async def chat(self, messages: list[ChatMessageIn], model: str) -> ProviderReply:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
        }
        try:
            async with self._client.stream("POST", "/api/chat", json=payload) as response:
                if response.status_code != 200:
                    raise ProviderError("provider_unavailable")
                body = await self._read_bounded(response)
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError("provider_timeout") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("provider_unavailable") from exc
        try:
            content = json.loads(body)["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("provider_bad_reply") from exc
        if not isinstance(content, str):
            raise ProviderError("provider_bad_reply")
        return ProviderReply(text=content, model=model)

    async def aclose(self) -> None:
        await self._client.aclose()
