"""Fase 7 — pipeline do orquestrador (deps mockadas, sqlite in-memory)."""
from __future__ import annotations

import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from veltron_agent import orchestrator
from veltron_agent.agent.schemas import Collected, SessionState, StateUpdate
from veltron_agent.db import engine as engine_mod
from veltron_agent.db import sessions
from veltron_agent.db.models import Base
from veltron_agent.team.runner import TurnResult


@pytest_asyncio.fixture
async def db():
    eng = create_async_engine(
        "sqlite+aiosqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    engine_mod._engine = eng
    engine_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await eng.dispose()
    engine_mod._engine = None
    engine_mod._session_factory = None


# --- funções puras ---


def test_dispatch_tom():
    assert orchestrator.dispatch_deterministic(
        SessionState(), StateUpdate(sentiment="irritado")
    )["tom_turno"] == "cauteloso"
    assert orchestrator.dispatch_deterministic(
        SessionState(), StateUpdate(sentiment="positivo")
    )["tom_turno"] == "entusiasmado"


def test_auto_escalate_optout():
    assert orchestrator.auto_escalate_after_funnel(
        SessionState(), StateUpdate(intent="opt_out")
    ) == "handoff_solicitado"


def test_auto_escalate_pedido_humano_threshold():
    state = SessionState(humano_solicitado_count=2)
    assert orchestrator.auto_escalate_after_funnel(
        state, StateUpdate(intent="pedido_humano")
    ) == "handoff_solicitado"


def test_auto_escalate_qualificado_on_complete_funnel():
    state = SessionState(
        collected=Collected(
            perfil="consumidor_final", finalidade="trabalho", modelo_interesse="X11",
            modelo_interesse_confirmado=True, forma_pagamento="pix", cidade="Rio", nome="J",
        )
    )
    assert orchestrator.auto_escalate_after_funnel(
        state, StateUpdate()
    ) == "qualificado_handoff"


def test_auto_escalate_none_when_incomplete():
    assert orchestrator.auto_escalate_after_funnel(SessionState(), StateUpdate()) is None


# --- pipeline completo (mocks) ---


def _patch_pipeline(monkeypatch, *, update, turn_result, terminal_capture):
    async def fake_latest(cid, **kw):
        return None

    async def fake_load_inv():
        return [{"id": "x11", "modelo": "X11", "disponivel": True, "status": "ATIVO",
                 "fotos": [], "videos": []}]

    async def fake_updater(**kw):
        return update

    async def fake_team(**kw):
        return turn_result

    sent = []

    async def fake_send(cid, msg, **kw):
        sent.append((cid, msg, kw.get("attachments")))
        return {}

    async def fake_handoff(cid, state, **kw):
        terminal_capture.append(kw.get("terminal_reason"))

    monkeypatch.setattr(orchestrator.conversations, "get_latest_conversation_id", fake_latest)
    monkeypatch.setattr(orchestrator.conversations, "send_message", fake_send)
    monkeypatch.setattr(orchestrator.inventory_tool, "load_inventory", fake_load_inv)
    monkeypatch.setattr(orchestrator.updater_mod, "run_updater", fake_updater)
    monkeypatch.setattr(orchestrator.team_runner, "run_team_turn", fake_team)
    monkeypatch.setattr(orchestrator.handoff_tool, "encaminhar_para_priscila", fake_handoff)
    return sent


async def test_turn_happy_path_saves_and_sends(db, monkeypatch):
    terminal = []
    sent = _patch_pipeline(
        monkeypatch,
        update=StateUpdate(collected=Collected(perfil="consumidor_final")),
        turn_result=TurnResult(bubbles=["Olá!", "Qual seu nome?"]),
        terminal_capture=terminal,
    )
    await orchestrator._run_turn_inner("ct-1", "oi quero scooter", None)

    assert [s[1] for s in sent] == ["Olá!", "Qual seu nome?"]
    assert terminal == []  # sem handoff
    saved = await sessions.load("ct-1")
    assert saved is not None
    assert saved.terminal_reason is None
    assert saved.state["greeted"] is True


async def test_turn_endereco_triggers_handoff(db, monkeypatch):
    terminal = []
    _patch_pipeline(
        monkeypatch,
        update=StateUpdate(topics=["endereco_galpao"]),
        turn_result=TurnResult(bubbles=["texto seguro"]),
        terminal_capture=terminal,
    )
    await orchestrator._run_turn_inner("ct-2", "onde fica a loja?", "+55219")

    assert terminal == ["handoff_solicitado"]
    saved = await sessions.load("ct-2")
    assert saved.terminal_reason == "handoff_solicitado"


async def test_turn_skips_when_already_terminal(db, monkeypatch):
    # cria sessão já terminal
    orm = await sessions.load_or_new("ct-3")
    orm.terminal_reason = "abandonado"
    orm.state = SessionState(terminal_reason="abandonado").model_dump()
    await sessions.save(orm)

    called = {"updater": False}

    async def should_not_run(**kw):
        called["updater"] = True
        return StateUpdate()

    monkeypatch.setattr(orchestrator.updater_mod, "run_updater", should_not_run)
    await orchestrator._run_turn_inner("ct-3", "oi", None)
    assert called["updater"] is False  # pipeline abortou no passo 1
