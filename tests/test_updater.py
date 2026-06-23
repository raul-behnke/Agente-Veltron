"""Fase 4 — schemas de estado + updater (merge + extração mockada)."""
from __future__ import annotations

from veltron_agent import llm
from veltron_agent.agent import updater
from veltron_agent.agent.schemas import (
    Collected,
    SessionState,
    StateUpdate,
    compute_missing,
)

# --- compute_missing ---


def test_missing_consumidor_order():
    miss = compute_missing(Collected())
    assert miss[0] == "perfil"  # destrava o resto
    assert "finalidade" in miss
    assert "nome" in miss


def test_missing_consumidor_partial():
    c = Collected(perfil="consumidor_final", finalidade="trabalho")
    miss = compute_missing(c)
    assert "perfil" not in miss
    assert "finalidade" not in miss
    assert "modelo_interesse" in miss


def test_missing_lojista_branch():
    c = Collected(perfil="lojista")
    miss = compute_missing(c)
    assert "cnpj" in miss
    assert "quantidade_unidades" in miss
    # campos de consumidor não entram no ramo lojista
    assert "finalidade" not in miss


def test_missing_lojista_bool_false_counts_as_present():
    c = Collected(perfil="lojista", ja_trabalha_motos=False)
    miss = compute_missing(c)
    assert "ja_trabalha_motos" not in miss  # False é resposta válida


def test_confirmado_false_is_missing():
    c = Collected(modelo_interesse="X11", modelo_interesse_confirmado=False)
    assert "modelo_interesse_confirmado" in compute_missing(c)


# --- merge_into_state ---


def test_merge_fills_collected():
    state = SessionState()
    upd = StateUpdate(
        stage="descoberta",
        collected=Collected(perfil="consumidor_final", finalidade="trabalho"),
        sentiment="positivo",
    )
    new = updater.merge_into_state(state, upd)
    assert new.collected.perfil == "consumidor_final"
    assert new.collected.finalidade == "trabalho"
    assert new.stage == "descoberta"
    assert new.last_sentiment == "positivo"


def test_merge_does_not_clobber_with_none():
    state = SessionState(collected=Collected(nome="Joao", perfil="consumidor_final"))
    upd = StateUpdate(collected=Collected(finalidade="lazer"))  # nome/perfil None
    new = updater.merge_into_state(state, upd)
    assert new.collected.nome == "Joao"
    assert new.collected.perfil == "consumidor_final"
    assert new.collected.finalidade == "lazer"


def test_modelo_nominado_vence_e_reseta_confirmacao():
    state = SessionState(
        collected=Collected(modelo_interesse="X11", modelo_interesse_confirmado=True)
    )
    upd = StateUpdate(collected=Collected(modelo_interesse="X13"))
    new = updater.merge_into_state(state, upd)
    assert new.collected.modelo_interesse == "X13"
    assert new.collected.modelo_interesse_confirmado is False  # resetou


def test_confirmado_sticky_quando_mesmo_modelo():
    state = SessionState(
        collected=Collected(modelo_interesse="X11", modelo_interesse_confirmado=True)
    )
    upd = StateUpdate(collected=Collected(modelo_interesse_confirmado=False))
    new = updater.merge_into_state(state, upd)
    assert new.collected.modelo_interesse_confirmado is True  # não desfaz


def test_merge_counts_and_terminal():
    state = SessionState()
    upd = StateUpdate(
        humano_solicitado_count_delta=1,
        ai_identity_asked_count_delta=1,
        escalacao_pendente_motivo_set="pediu_humano",
        terminal_reason=None,
    )
    new = updater.merge_into_state(state, upd)
    assert new.humano_solicitado_count == 1
    assert new.ai_identity_asked_count == 1
    assert new.escalacao_pendente_motivo == "pediu_humano"


# --- run_updater (LLM mockado) ---


async def test_run_updater_calls_llm(monkeypatch):
    captured = {}

    async def fake_parse(*, model, schema, system, user, component, temperature):
        captured["model"] = model
        captured["user"] = user
        captured["component"] = component
        captured["temperature"] = temperature
        return StateUpdate(collected=Collected(perfil="lojista"), intent="qualificar")

    monkeypatch.setattr(llm, "parse_structured", fake_parse)

    state = SessionState()
    out = await updater.run_updater(
        state=state,
        user_text="tenho uma loja, quero revender",
        model_names=["X11", "X13"],
    )
    assert out.collected.perfil == "lojista"
    assert captured["component"] == "updater"
    assert captured["temperature"] == 0.0
    assert "X11" in captured["user"]  # model_names injetados no prompt
    assert "tenho uma loja" in captured["user"]
