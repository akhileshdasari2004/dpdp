"""The committed Next.js export in gds/static: what each page loads, and what its policy allows."""

from __future__ import annotations

import html
import re
from pathlib import Path

import pytest

from gds.demo import is_demo_path_allowed

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "gds" / "static"
PAGES = ("index.html", "landing.html", "demo.html")


def _page(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _assets(name: str) -> list[str]:
    """Files a page loads (not the links a reader can follow), as served paths."""
    refs = re.findall(r'<(?:script|img)\b[^>]*?\ssrc="([^"]+)"', _page(name))
    refs += re.findall(r'<link\b[^>]*?\shref="([^"]+)"', _page(name))
    return [ref if ref.startswith("/") else "/ui/" + ref for ref in refs if not ref.startswith("data:")]


def _policy(name: str) -> str:
    found = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', _page(name))
    assert found, name
    return html.unescape(found.group(1))


@pytest.mark.parametrize("name", PAGES)
def test_every_file_a_page_loads_exists(name: str) -> None:
    for ref in _assets(name):
        assert ref.startswith("/ui/"), ref
        assert (STATIC / ref.removeprefix("/ui/")).is_file(), ref


@pytest.mark.parametrize("name", PAGES)
def test_pages_have_a_strict_script_policy_and_no_inline_script(name: str) -> None:
    script_src = re.search(r"script-src ([^;]+)", _policy(name)).group(1)
    assert script_src == ("'none'" if name == "landing.html" else "'self'")
    for attributes, body in re.findall(r"<script\b([^>]*)>(.*?)</script>", _page(name), re.S):
        assert not body.strip() or 'type="application/json"' in attributes, name
    assert not re.search(r"<[^>]+\son[a-z]+=", _page(name)), "inline event handler"
    # The policy must come before the first thing it governs.
    assert _page(name).index("Content-Security-Policy") < min(
        i for i in (_page(name).find("<script"), _page(name).find("<link"), _page(name).find("<style")) if i >= 0)


def test_product_page_ships_no_script() -> None:
    assert "<script" not in _page("landing.html")


@pytest.mark.parametrize("name", ("landing.html", "demo.html"))
def test_demo_server_allows_everything_its_pages_load(name: str) -> None:
    for ref in _assets(name):
        assert is_demo_path_allowed(ref), ref


def test_demo_server_does_not_serve_the_console_script() -> None:
    console = [ref for ref in _assets("index.html") if "/chunks/pages/index-" in ref]
    assert console
    for ref in console + ["/ui/index.html"]:
        assert not is_demo_path_allowed(ref), ref


def test_hand_written_files_match_their_sources() -> None:
    """Catches an edit to frontend/public that was not rebuilt, or an edit made to the output."""
    for name in ("style.css", "theme.js", "architecture.svg"):
        assert (STATIC / name).read_bytes() == (ROOT / "frontend" / "public" / name).read_bytes(), name
