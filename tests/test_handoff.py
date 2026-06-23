"""Fase 7 — nota consolidada + encaminhar_para_priscila (GHL mockado)."""
from __future__ import annotations

from veltron_agent.agent.schemas import Collected, SessionState
from veltron_agent.ghl import contacts, workflows
from veltron_agent.tools import handoff
from veltron_agent.tools.terminal import build_consolidated_note


def test_note_consumidor():
    state = SessionState(
        collected=Collected(
            nome="João", perfil="consumidor_final", finalidade="trabalho",
            modelo_interesse="X11", modelo_interesse_confirmado=True,
            forma_pagamento="pix", cidade="Rio",
        )
    )
    nota = build_consolidated_note(
        state, terminal_reason="qualificado_handoff",
        handoff_reason="lead quente", phone="+5521999",
    )
    assert "[VELTRON] Qualificação — qualificado_handoff" in nota
    assert "João" in nota and "+5521999" in nota
    assert "X11 (confirmado)" in nota
    assert "lead quente" in nota
    assert "lojista" not in nota.lower()


def test_note_lojista_extra_fields():
    state = SessionState(
        collected=Collected(
            perfil="lojista", cnpj="12.345", ja_trabalha_motos=True, quantidade_unidades=10
        )
    )
    nota = build_consolidated_note(state, terminal_reason="handoff_solicitado")
    assert "(lojista) CNPJ: 12.345" in nota
    assert "qtd unidades: 10" in nota


async def test_encaminhar_calls_all_steps(monkeypatch):
    calls = []

    async def rec_remove_tag(cid, tags, **kw):
        calls.append(("remove_tag", cid, tags))

    async def rec_add_note(cid, body, **kw):
        calls.append(("add_note", cid, body))

    async def rec_workflow(cid, wf=None, **kw):
        calls.append(("workflow", cid, wf))

    monkeypatch.setattr(contacts, "remove_tag", rec_remove_tag)
    monkeypatch.setattr(contacts, "add_note", rec_add_note)
    monkeypatch.setattr(workflows, "add_to_workflow", rec_workflow)

    state = SessionState(collected=Collected(perfil="consumidor_final"))
    await handoff.encaminhar_para_priscila(
        "ct-1", state, terminal_reason="handoff_solicitado", handoff_reason="pediu humano"
    )
    kinds = [c[0] for c in calls]
    assert kinds == ["remove_tag", "add_note", "workflow"]


async def test_encaminhar_tolerant_to_partial_failure(monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("ghl down")

    async def ok(*a, **k):
        return {}

    monkeypatch.setattr(contacts, "remove_tag", boom)  # falha 1º passo
    monkeypatch.setattr(contacts, "add_note", ok)
    monkeypatch.setattr(workflows, "add_to_workflow", ok)

    state = SessionState()
    # não deve levantar
    await handoff.encaminhar_para_priscila("ct-2", state, terminal_reason="handoff_erro")
