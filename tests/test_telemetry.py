"""Fase 8 — flush de usage → agent_events com custo."""
from __future__ import annotations

import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from veltron_agent import orchestrator
from veltron_agent import usage as usage_sink
from veltron_agent.db import engine as engine_mod
from veltron_agent.db import events
from veltron_agent.db.models import Base


@pytest_asyncio.fixture
async def db():
    eng = create_async_engine(
        "sqlite+aiosqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    engine_mod._engine = eng
    engine_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await events.seed_pricing()
    yield
    await eng.dispose()
    engine_mod._engine = None
    engine_mod._session_factory = None


async def test_flush_emits_cost_events(db):
    usage_sink.start_turn()
    usage_sink.record(component="updater", model="gpt-4o-mini", tokens_input=1000, tokens_output=500)
    usage_sink.record(component="whisper", model="whisper-1", audio_seconds=30)

    await orchestrator._flush_usage_events("ct-1", "cv-1")

    evs = await events.recent_events("ct-1")
    assert len(evs) == 2
    types = {e.event_type for e in evs}
    assert types == {"LLM_CALL", "WHISPER_TRANSCRIPTION"}
    assert all(e.cost_usd > 0 for e in evs)
    # envelope canônico: cursor id + schema_version
    assert all(e.id is not None for e in evs)
    assert all(e.schema_version == 1 for e in evs)
    # payload canônico (§3.1/§3.2): tokens crus + custo + versão de pricing
    llm = next(e for e in evs if e.event_type == "LLM_CALL")
    assert llm.payload["input_tokens"] == 1000
    assert llm.payload["output_tokens"] == 500
    assert llm.payload["total_tokens"] == 1500
    assert llm.payload["cost_brl"] > 0
    assert llm.payload["pricing_version"] == events.PRICING_VERSION
    assert llm.payload["usd_brl_rate"] == 5.40
    wsp = next(e for e in evs if e.event_type == "WHISPER_TRANSCRIPTION")
    assert wsp.payload["audio_seconds"] == 30
    # sink drenado
    assert usage_sink.drain() == []
