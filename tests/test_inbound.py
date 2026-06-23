"""Fase 7 — webhook inbound (tag-gate, áudio, dispatch)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from veltron_agent import orchestrator
from veltron_agent.audio import whisper
from veltron_agent.endpoints import inbound as inbound_mod
from veltron_agent.main import app

SECRET = "test-secret"  # do conftest


@pytest.fixture
def client(monkeypatch):
    dispatched = []

    def fake_process(contact_id, body, *, phone=None):
        dispatched.append({"contact_id": contact_id, "body": body, "phone": phone})

    monkeypatch.setattr(orchestrator, "process_turn", fake_process)
    monkeypatch.setattr(inbound_mod.orchestrator, "process_turn", fake_process)
    c = TestClient(app)
    c.dispatched = dispatched
    return c


def _post(client, payload):
    return client.post(f"/inbound?secret={SECRET}", json=payload)


def test_rejects_bad_secret(client):
    r = client.post("/inbound?secret=wrong", json={"contactId": "x"})
    assert r.status_code == 403


def test_ignores_no_contact(client):
    r = _post(client, {"body": "oi"})
    assert r.json()["status"] == "ignored"


def test_ignores_not_gated(client, monkeypatch):
    async def fake_contact(cid, **kw):
        return {"tags": ["outra-tag"]}  # contato sem a tag de gate

    monkeypatch.setattr(inbound_mod.contacts, "get_contact", fake_contact)
    r = _post(client, {"contactId": "ct1", "body": "oi", "tags": ["outra-tag"]})
    assert r.json()["reason"] == "not_agent_gated"


def test_gated_via_contact_fallback(client, monkeypatch):
    # payload sem tags, mas contato tem a tag → aceita (caso real GHL)
    async def fake_contact(cid, **kw):
        return {"tags": ["agente-ia"]}

    monkeypatch.setattr(inbound_mod.contacts, "get_contact", fake_contact)
    r = _post(client, {"contactId": "ct1", "body": "quero scooter"})
    assert r.json()["status"] == "accepted"


def test_accepts_gated(client):
    r = _post(client, {"contactId": "ct1", "body": "quero uma scooter", "tags": ["agente-ia"]})
    assert r.json()["status"] == "accepted"
    assert client.dispatched[0]["body"] == "quero uma scooter"
    assert client.dispatched[0]["contact_id"] == "ct1"


def test_empty_body_ignored(client):
    r = _post(client, {"contactId": "ct1", "body": "   ", "tags": ["agente-ia"]})
    assert r.json()["reason"] == "empty"


def test_audio_transcribed(client, monkeypatch):
    async def fake_transcribe(url):
        return "transcrição do áudio"

    monkeypatch.setattr(whisper, "transcribe_url", fake_transcribe)
    monkeypatch.setattr(inbound_mod.whisper, "transcribe_url", fake_transcribe)

    r = _post(
        client,
        {
            "contactId": "ct1",
            "tags": ["agente-ia"],
            "message": {"type": "audio", "attachments": ["https://x/a.ogg"]},
        },
    )
    assert r.json()["status"] == "accepted"
    assert "transcrição do áudio" in client.dispatched[0]["body"]
