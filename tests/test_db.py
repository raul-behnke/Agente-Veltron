"""Fase 2 — round-trip de sessões, emit_event e cálculo de custo (sqlite in-memory)."""
from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from veltron_agent.db import engine as engine_mod
from veltron_agent.db import events, sessions
from veltron_agent.db.models import Base


@pytest_asyncio.fixture
async def db():
    """Engine sqlite in-memory compartilhado (StaticPool) injetado nos globals."""
    test_engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine_mod._engine = test_engine
    engine_mod._session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await test_engine.dispose()
    engine_mod._engine = None
    engine_mod._session_factory = None


async def test_init_schema_idempotent(db):
    await sessions.init_schema()  # roda de novo, não deve falhar


async def test_session_round_trip(db):
    s = await sessions.load_or_new("ct-1")
    assert s.contact_id == "ct-1"
    assert s.state == {}

    s.state = {"stage": "greet", "collected": {"finalidade": "trabalho"}}
    await sessions.save(s)

    loaded = await sessions.load("ct-1")
    assert loaded is not None
    assert loaded.state["stage"] == "greet"
    assert loaded.state["collected"]["finalidade"] == "trabalho"
    assert loaded.terminal_reason is None


async def test_session_update_and_terminal(db):
    s = await sessions.load_or_new("ct-2")
    await sessions.save(s)

    s2 = await sessions.load("ct-2")
    s2.state = {"stage": "done"}
    s2.terminal_reason = "handoff_solicitado"
    await sessions.save(s2)

    again = await sessions.load("ct-2")
    assert again.terminal_reason == "handoff_solicitado"
    assert again.state["stage"] == "done"


async def test_load_missing_returns_none(db):
    assert await sessions.load("nope") is None


async def test_delete(db):
    s = await sessions.load_or_new("ct-3")
    await sessions.save(s)
    await sessions.delete("ct-3")
    assert await sessions.load("ct-3") is None


async def test_list_active(db):
    a = await sessions.load_or_new("a")
    await sessions.save(a)
    b = await sessions.load_or_new("b")
    b.terminal_reason = "fora_escopo"
    await sessions.save(b)

    active = await sessions.list_active()
    ids = {s.contact_id for s in active}
    assert "a" in ids
    assert "b" not in ids


async def test_seed_and_compute_cost(db):
    await events.seed_pricing()
    # 1M input + 1M output em gpt-4o-mini = 0.15 + 0.60 = 0.75 USD
    usd, brl = await events.compute_cost("gpt-4o-mini", 1_000_000, 1_000_000)
    assert usd == pytest.approx(0.75)
    assert brl == pytest.approx(0.75 * 5.40)


async def test_compute_cost_whisper(db):
    await events.seed_pricing()
    # 60s = 1min * 0.006 USD
    usd, _ = await events.compute_cost("whisper-1", whisper_seconds=60)
    assert usd == pytest.approx(0.006)


async def test_compute_cost_unknown_model_is_zero(db):
    usd, brl = await events.compute_cost("gpt-9000", 1000, 1000)
    assert usd == 0.0
    assert brl == 0.0


async def test_emit_event_with_cost(db):
    await events.seed_pricing()
    ev = await events.emit_event(
        "llm_call",
        contact_id="ct-1",
        conversation_id="cv-1",
        payload={"component": "updater"},
        model="gpt-4o-mini",
        prompt_tokens=1000,
        completion_tokens=500,
    )
    assert ev.event_id
    assert ev.event_type == "llm_call"
    assert ev.total_tokens == 1500
    assert ev.cost_usd > 0
    assert ev.cost_brl == pytest.approx(ev.cost_usd * 5.40)

    recent = await events.recent_events("ct-1")
    assert len(recent) == 1
    assert recent[0].payload["component"] == "updater"


async def test_emit_event_without_model_zero_cost(db):
    ev = await events.emit_event("handoff", contact_id="ct-9", payload={"reason": "x"})
    assert ev.cost_usd == 0.0
    assert ev.total_tokens == 0
    assert ev.model is None
