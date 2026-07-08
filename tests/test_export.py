"""Blocker 4 — endpoint /export/events (HMAC + envelope canônico)."""
from __future__ import annotations

import hashlib
import hmac
import os

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from veltron_agent import usage as usage_sink
from veltron_agent import orchestrator
from veltron_agent.db import engine as engine_mod
from veltron_agent.db import events
from veltron_agent.db.models import Base

SECRET = "test-export-secret"


def _hmac(since: int) -> str:
    return hmac.new(SECRET.encode(), str(since).encode(), hashlib.sha256).hexdigest()


@pytest_asyncio.fixture
async def app_db(monkeypatch):
    monkeypatch.setenv("ZOI_EXPORT_SECRET", SECRET)
    eng = create_async_engine(
        "sqlite+aiosqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    engine_mod._engine = eng
    engine_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await events.seed_pricing()
    # popula 2 eventos via drain do orchestrator
    usage_sink.start_turn()
    usage_sink.record(component="updater", model="gpt-4o-mini", tokens_input=1000, tokens_output=500)
    usage_sink.record(component="whisper", model="whisper-1", audio_seconds=30)
    await orchestrator._flush_usage_events("ct-1", "cv-1")

    from veltron_agent.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as ac:
        yield ac
    await eng.dispose()
    engine_mod._engine = None
    engine_mod._session_factory = None


async def test_export_requires_secret(app_db):
    r = await app_db.get("/export/events?since=0")
    assert r.status_code == 401


async def test_export_rejects_bad_secret(app_db):
    r = await app_db.get("/export/events?since=0&secret=wrong")
    assert r.status_code == 401


async def test_export_returns_canonical_envelope(app_db):
    r = await app_db.get(f"/export/events?since=0&secret={_hmac(0)}")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 2
    assert body["next_cursor"] is not None
    ev = body["events"][0]
    for k in ("event_id", "schema_version", "event_type", "client", "agent", "occurred_at", "payload"):
        assert k in ev
    assert ev["client"] == "veltron"
    assert ev["agent"] == "vera-veltron"
    assert ev["event_type"] in ("LLM_CALL", "WHISPER_TRANSCRIPTION")


async def test_export_cursor_pagination(app_db):
    # ids autoincrement = 1,2. Cursor since=1 -> retorna só o 2º evento.
    r = await app_db.get(f"/export/events?since=1&secret={_hmac(1)}")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 1
    assert body["next_cursor"] == 2
