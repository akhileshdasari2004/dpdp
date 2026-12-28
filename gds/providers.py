"""Provider adapters. The mock provider makes no network calls and is always labelled as mock."""

from __future__ import annotations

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

    async def chat(self, messages: list[ChatMessageIn], model: str) -> ProviderReply:
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        text = f"[MOCK PROVIDER, no model used] You wrote: {last_user}"
        return ProviderReply(text=text, model=model)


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
        self._client = httpx.AsyncClient(
            base_url=self.base_url, timeout=timeout_s, transport=transport
        )

    async def chat(self, messages: list[ChatMessageIn], model: str) -> ProviderReply:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
        }
        try:
            response = await self._client.post("/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError("provider_timeout") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("provider_unavailable") from exc
        if response.status_code != 200:
            raise ProviderError("provider_unavailable")
        if len(response.content) > self.max_reply_bytes:
            raise ProviderError("provider_reply_too_large")
        try:
            content = response.json()["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("provider_bad_reply") from exc
        if not isinstance(content, str):
            raise ProviderError("provider_bad_reply")
        return ProviderReply(text=content, model=model)

    async def aclose(self) -> None:
        await self._client.aclose()
