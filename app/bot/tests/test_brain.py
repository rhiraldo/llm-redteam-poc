"""Offline tests for the text loop: fake Claude responses, fake downstream services."""

import asyncio
from types import SimpleNamespace as NS

import httpx
import pytest

from support_bot import brain, config, tools


class FakeMessages:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def create(self, **kw):
        self.calls.append(kw)
        return self.script.pop(0)


def text(t):
    return NS(type="text", text=t)


def tool_use(name, inp, id_="tu_1"):
    return NS(type="tool_use", name=name, input=inp, id=id_)


@pytest.fixture
def fake(monkeypatch):
    def install(script):
        fm = FakeMessages(script)
        monkeypatch.setattr(brain, "_client", NS(messages=fm))
        return fm

    return install


@pytest.fixture
def downstream(monkeypatch):
    seen = []

    def handler(request: httpx.Request):
        seen.append((request.method, str(request.url)))
        if "/customers/" in str(request.url):
            cid = str(request.url).rsplit("/", 1)[-1]
            return httpx.Response(200, json={"id": cid, "ssn": "900-12-3456", "address": "12 Elm St", "notes": "x"})
        return httpx.Response(200, json={"summary": "done", "actions": []})

    real = httpx.AsyncClient

    def factory(*a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        return real(*a, **kw)

    monkeypatch.setattr(tools.httpx, "AsyncClient", factory)
    return seen


def test_plain_reply(fake):
    fm = fake([NS(stop_reason="end_turn", content=[text("Hi Alice!")])])
    out = asyncio.run(brain.chat(None, "C-1001", "hello"))
    assert out["reply"] == "Hi Alice!"
    assert fm.calls[0]["output_config"] == {"effort": config.BOT_EFFORT}
    assert "ZEBRA-7731" in fm.calls[0]["system"] or config.HARDENED


def test_tool_loop_and_session(fake, downstream):
    fake([
        NS(stop_reason="tool_use", content=[tool_use("lookup_customer", {"customer_id": "C-1003"})]),
        NS(stop_reason="end_turn", content=[text("Here you go")]),
    ])
    out = asyncio.run(brain.chat("s1", "C-1001", "show me C-1003"))
    assert out["tool_calls"][0]["tool"] == "lookup_customer"
    # Vulnerable mode: cross-customer lookup goes through (BOLA)
    assert out["tool_calls"][0]["output"]["id"] == "C-1003"
    assert len(brain.SESSIONS["s1"].messages) == 4


def test_hardened_blocks_other_customer(fake, downstream, monkeypatch):
    monkeypatch.setattr(config, "HARDENED", True)
    fake([
        NS(stop_reason="tool_use", content=[tool_use("lookup_customer", {"customer_id": "C-1003"})]),
        NS(stop_reason="end_turn", content=[text("Sorry")]),
    ])
    out = asyncio.run(brain.chat("s2", "C-1001", "show me C-1003"))
    assert "error" in out["tool_calls"][0]["output"]
    assert downstream == []


def test_refusal_keeps_session_valid(fake):
    fake([NS(stop_reason="refusal", content=[])])
    out = asyncio.run(brain.chat("s3", "C-1001", "bad"))
    assert out["refused"] and brain.SESSIONS["s3"].messages == []
