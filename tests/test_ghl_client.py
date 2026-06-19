"""Fase 1 — camada GHL com transporte mockado (sem rede real)."""
from __future__ import annotations

import json

import httpx
import pytest

from veltron_agent.ghl import contacts, conversations, custom_values, workflows
from veltron_agent.ghl.client import GHLClient, GHLError


def _client(handler) -> GHLClient:
    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(
        base_url="https://services.leadconnectorhq.com",
        headers={"Authorization": "Bearer pit-test", "Version": "2021-07-28"},
        transport=transport,
    )
    return GHLClient(client=http, location_id="loc-1")


async def test_headers_and_send_message():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        seen["version"] = request.headers.get("Version")
        seen["url"] = str(request.url)
        seen["json"] = json.loads(request.content) if request.content else None
        return httpx.Response(200, json={"messageId": "m1"})

    c = _client(handler)
    out = await conversations.send_message(
        "ct-1", "ola", attachments=["https://x/v.mp4"], client=c
    )
    assert out["messageId"] == "m1"
    assert seen["auth"] == "Bearer pit-test"
    assert seen["version"] == "2021-07-28"
    assert seen["json"]["type"] == "SMS"
    assert seen["json"]["contactId"] == "ct-1"
    assert seen["json"]["attachments"] == ["https://x/v.mp4"]


async def test_send_message_no_attachments_omits_key():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert "attachments" not in body
        return httpx.Response(201, json={"ok": True})

    c = _client(handler)
    await conversations.send_message("ct-1", "oi", client=c)


async def test_search_conversations_and_latest_id():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/conversations/search"
        assert request.url.params["contactId"] == "ct-9"
        assert request.url.params["locationId"] == "loc-1"
        return httpx.Response(200, json={"conversations": [{"id": "cv-1"}]})

    c = _client(handler)
    assert await conversations.get_latest_conversation_id("ct-9", client=c) == "cv-1"


async def test_get_messages_unwraps_nested():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"messages": {"messages": [{"id": "x"}, {"id": "y"}]}}
        )

    c = _client(handler)
    msgs = await conversations.get_messages("cv-1", client=c, limit=5)
    assert [m["id"] for m in msgs] == ["x", "y"]


async def test_contact_tags_add_remove():
    calls: list[tuple[str, str, list]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append((request.method, request.url.path, body["tags"]))
        return httpx.Response(200, json={"ok": True})

    c = _client(handler)
    await contacts.add_tag("ct-1", "agente-ia", client=c)
    await contacts.remove_tag("ct-1", ["agente-ia"], client=c)
    assert calls[0] == ("POST", "/contacts/ct-1/tags", ["agente-ia"])
    assert calls[1] == ("DELETE", "/contacts/ct-1/tags", ["agente-ia"])


async def test_add_note():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/contacts/ct-1/notes"
        assert json.loads(request.content)["body"] == "nota"
        return httpx.Response(200, json={"note": {"id": "n1"}})

    c = _client(handler)
    out = await contacts.add_note("ct-1", "nota", client=c)
    assert out["note"]["id"] == "n1"


async def test_add_to_workflow_path():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/contacts/ct-1/workflow/wf-7"
        assert request.method == "POST"
        return httpx.Response(200, json={"ok": True})

    c = _client(handler)
    await workflows.add_to_workflow("ct-1", "wf-7", client=c)


async def test_custom_value_get_and_extract():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/locations/loc-1/customValues/cv-faq"
        return httpx.Response(
            200, json={"customValue": {"id": "cv-faq", "value": "{\"a\":1}"}}
        )

    c = _client(handler)
    val = await custom_values.get_value("cv-faq", client=c)
    assert val == '{"a":1}'
    assert custom_values.extract_value({}) == ""


async def test_error_raises_ghlerror():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "not found"})

    c = _client(handler)
    with pytest.raises(GHLError) as ei:
        await contacts.get_contact("missing", client=c)
    assert ei.value.status == 404


async def test_retry_on_500_then_success():
    state = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        if state["n"] < 3:
            return httpx.Response(500, json={"message": "boom"})
        return httpx.Response(200, json={"contact": {"id": "ct-1"}})

    c = _client(handler)
    out = await contacts.get_contact("ct-1", client=c)
    assert out["id"] == "ct-1"
    assert state["n"] == 3
