"""Phase 6 reliability tests: database and disk write failures fail closed, and nothing sensitive is returned.

Each test injects the failure with monkeypatch, so no real disk is filled. The mock provider is counted, so a
test can show whether anything was forwarded. Values in the test text are synthetic.
"""

from __future__ import annotations

import errno
import re
import sqlite3
from pathlib import Path

import gds.evidence as evidence_module
import gds.providers as providers_module
from gds.store import Store

RAW_EMAIL = "jane.doe@example.org"
RAW_CARD = "4111 1111 1111 1111"


def _count_provider_calls(monkeypatch) -> list[int]:
    calls = [0]
    original = providers_module.MockProvider.chat

    async def counting(self, messages, model):  # noqa: ANN001 - provider signature
        calls[0] += 1
        return await original(self, messages, model)

    monkeypatch.setattr(providers_module.MockProvider, "chat", counting)
    return calls


def _chat(client, client_headers, text: str):
    return client.post(
        "/v1/chat/completions",
        json={"model": "gds-mock", "messages": [{"role": "user", "content": text}]},
        headers=client_headers,
    )


def test_audit_failure_before_forwarding_sends_nothing(client, client_headers, monkeypatch) -> None:
    calls = _count_provider_calls(monkeypatch)

    def disk_full(self, **fields):  # noqa: ANN001
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Store, "insert_audit", disk_full)
    response = _chat(client, client_headers, f"Write to {RAW_EMAIL} please")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "audit_unavailable"
    assert calls[0] == 0
    assert RAW_EMAIL not in response.text


def test_failed_final_audit_withholds_the_reply(client, client_headers, monkeypatch) -> None:
    calls = _count_provider_calls(monkeypatch)

    def disk_full(self, request_id, **fields):  # noqa: ANN001
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Store, "update_audit", disk_full)
    response = _chat(client, client_headers, f"Write to {RAW_EMAIL} please")
    # The masked request was forwarded once, but the client gets no reply without a completed record.
    assert calls[0] == 1
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "audit_unavailable"
    assert "MOCK PROVIDER" not in response.text
    assert RAW_EMAIL not in response.text


def test_blocked_request_with_audit_failure_is_refused_and_not_forwarded(
    client, client_headers, monkeypatch
) -> None:
    calls = _count_provider_calls(monkeypatch)

    def disk_full(self, **fields):  # noqa: ANN001
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Store, "insert_audit", disk_full)
    response = _chat(client, client_headers, f"Card {RAW_CARD} for the order")
    assert calls[0] == 0
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "audit_unavailable"
    assert RAW_CARD not in response.text


def test_evidence_export_disk_full_returns_fixed_code_and_leaves_no_partial_pair(
    client, admin_headers, settings, monkeypatch
) -> None:
    real_write = evidence_module._write_private
    secret_path = "/Volumes/private-location/export-secret/evidence.md"

    def fail_on_markdown(path: Path, text: str) -> None:
        if path.suffix == ".md":
            raise OSError(errno.ENOSPC, "No space left on device", secret_path)
        real_write(path, text)

    monkeypatch.setattr(evidence_module, "_write_private", fail_on_markdown)
    response = client.post(
        "/admin/evidence/export", json={"start": "2026-01-01", "end": "2026-12-31"}, headers=admin_headers,
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "export_write_failed"
    assert "export-secret" not in response.text and secret_path not in response.text
    leftovers = list(Path(settings.export_dir).glob("evidence_*"))
    assert leftovers == []  # the JSON written before the failure was removed too


def test_console_never_writes_server_text_as_html() -> None:
    """Server text must never reach innerHTML, insertAdjacentHTML or document.write (XSS guard).

    The console is React, which escapes text. These are the ways round that, checked in the sources the pages are
    built from. The one exception is the product page: it ships no JavaScript and inserts two repository files at
    build time, so no runtime value can reach it.
    """
    root = Path(__file__).resolve().parents[1]
    unsafe = re.compile(r"\.innerHTML\s*\+?=|insertAdjacentHTML\s*\(|document\.write\s*\(|outerHTML\s*=|dangerouslySetInnerHTML|\beval\s*\(|new Function\b")
    frontend = root / "frontend"
    sources = [p for folder in ("components", "lib", "pages") for p in (frontend / folder).rglob("*") if p.is_file()]
    sources += list((frontend / "public").glob("*.js")) + list((root / "gds" / "static").glob("*.js"))
    assert len(sources) > 15
    landing = frontend / "pages" / "landing.jsx"
    for path in sources:
        if path != landing:
            assert not unsafe.search(path.read_text(encoding="utf-8")), path.name
    text = landing.read_text(encoding="utf-8")
    assert "export const config = { unstable_runtimeJS: false };" in text
    assert re.findall(r"dangerouslySetInnerHTML=\{\{ __html: (\w+) \}\}", text) == ["css", "diagram"]
    assert text.count("dangerouslySetInnerHTML") == 2 and "innerHTML =" not in text


def test_console_assets_contain_no_external_references() -> None:
    static = Path(__file__).resolve().parents[1] / "gds" / "static"
    external = re.compile(r"(?:src|href)\s*=\s*[\"']https?://|@import\s+url\(\s*[\"']?https?://", re.I)
    for path in list(static.rglob("*.html")) + list(static.rglob("*.css")):
        assert not external.search(path.read_text(encoding="utf-8")), path.name


def test_chunked_body_over_the_cap_is_refused_before_it_is_read(client, client_headers, monkeypatch) -> None:
    calls = _count_provider_calls(monkeypatch)
    big = b'{"model":"gds-mock","messages":[{"role":"user","content":"' + b"a" * 300_000 + b'"}]}'

    def chunks():
        for i in range(0, len(big), 8192):
            yield big[i : i + 8192]

    response = client.post(
        "/v1/chat/completions",
        content=chunks(),
        headers={**client_headers, "content-type": "application/json"},
    )
    assert response.status_code == 411
    assert response.json()["error"]["code"] == "length_required"
    assert calls[0] == 0
