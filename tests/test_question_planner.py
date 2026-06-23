"""Fase 5 — planner determinístico + anti-repetição."""
from __future__ import annotations

from veltron_agent.agent import question_planner as qp
from veltron_agent.agent.schemas import Collected, SessionState


def test_first_question_is_perfil():
    assert qp.plan_next_question(SessionState()) == "perfil"


def test_skips_asked():
    state = SessionState()
    asked = ["perfil"]
    # perfil ainda falta mas já foi perguntado → vai pro próximo faltante
    assert qp.plan_next_question(state, asked) == "finalidade"


def test_advances_after_fill():
    state = SessionState(collected=Collected(perfil="consumidor_final"))
    assert qp.plan_next_question(state) == "finalidade"


def test_lojista_branch_questions():
    state = SessionState(collected=Collected(perfil="lojista"))
    nxt = qp.plan_next_question(state)
    assert nxt in {"cnpj", "ja_trabalha_motos", "quantidade_unidades"}


def test_all_asked_reasks_top_priority():
    state = SessionState()
    asked = ["perfil", "finalidade", "modelo_interesse", "modelo_interesse_confirmado",
             "forma_pagamento", "cidade", "nome"]
    assert qp.plan_next_question(state, asked) == "perfil"  # re-pergunta prioridade


def test_complete_funnel_returns_none():
    state = SessionState(
        collected=Collected(
            perfil="consumidor_final",
            finalidade="trabalho",
            modelo_interesse="X11",
            modelo_interesse_confirmado=True,
            forma_pagamento="pix",
            cidade="Rio",
            nome="Joao",
        )
    )
    assert qp.plan_next_question(state) is None
    assert qp.funnel_complete(state)


def test_push_asked_field_dedupes():
    asked = qp.push_asked_field([], "perfil")
    asked = qp.push_asked_field(asked, "perfil")
    asked = qp.push_asked_field(asked, "finalidade")
    assert asked == ["perfil", "finalidade"]


def test_question_hint():
    assert qp.question_hint("perfil") is not None
    assert qp.question_hint(None) is None
