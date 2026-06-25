"""Fase 5 — guards determinísticos (§7). Endereço nunca vaza."""
from __future__ import annotations

from veltron_agent.agent import guards
from veltron_agent.agent.schemas import Collected, SessionState, StateUpdate

# --- 7.1 endereço (SUPREMO) ---


def test_endereco_keyword_triggers_handoff():
    g = guards.endereco_guard(StateUpdate(), "onde fica a loja? posso ir ver?")
    assert g.triggered
    assert g.terminal_reason == "handoff_solicitado"
    assert g.safe_text == guards.SAFE_ENDERECO


def test_endereco_topic_triggers_handoff():
    upd = StateUpdate(topics=["endereco_galpao"])
    g = guards.endereco_guard(upd, "")
    assert g.triggered
    assert g.handoff_reason == "pediu endereço/visita/retirada"


def test_endereco_never_leaks_address_text():
    # texto seguro não contém endereço real, só encaminha
    assert "rua" not in guards.SAFE_ENDERECO.lower()
    assert "encaminh" in guards.SAFE_ENDERECO.lower() or "passar" in guards.SAFE_ENDERECO.lower()


def test_no_endereco_when_irrelevant():
    g = guards.endereco_guard(StateUpdate(), "qual a autonomia da X11?")
    assert not g.triggered


def test_apply_guards_endereco_supremo_short_circuits():
    state = SessionState()
    upd = StateUpdate(topics=["endereco_galpao", "fora_escopo"])
    out = guards.apply_guards(state, upd, "posso ir ver a moto?")
    assert out.terminal_reason == "handoff_solicitado"
    assert out.forced_text == guards.SAFE_ENDERECO
    assert out.price is None  # curto-circuitou antes do preço


# --- 7.2 preço por perfil ---


def test_price_none_perfil_blocks():
    assert guards.price_visibility(None).visibility == "nenhum"


def test_price_consumidor_varejo():
    assert guards.price_visibility("consumidor_final").visibility == "varejo"


def test_price_lojista_needs_confirmation():
    assert guards.price_visibility("lojista").visibility == "nenhum"
    assert guards.price_visibility("lojista", modelo_confirmado=True).visibility == "atacado"


def test_price_negociacao_forces_handoff():
    d = guards.price_visibility("consumidor_final", negociacao=True)
    assert d.visibility == "nenhum"
    assert d.handoff is True


def test_apply_guards_fora_escopo_handoff():
    state = SessionState(collected=Collected(perfil="consumidor_final"))
    upd = StateUpdate(topics=["fora_escopo"], collected=Collected(perfil="consumidor_final"))
    out = guards.apply_guards(state, upd, "consegue desconto?")
    assert out.terminal_reason == "handoff_solicitado"
    assert out.price.handoff is True


def test_apply_guards_atacado_incompleto_qualifica_sem_escalar():
    # Lojista pergunta preço de atacado com funil incompleto → NÃO escala, qualifica.
    state = SessionState(collected=Collected(perfil="lojista"))
    upd = StateUpdate(topics=["revenda_atacado"], collected=Collected(perfil="lojista"))
    out = guards.apply_guards(state, upd, "quais são os valores?")
    assert out.terminal_reason is None
    assert out.price.visibility == "nenhum"
    assert out.price.handoff is False


def test_apply_guards_atacado_completo_qualificado_handoff():
    # Funil lojista completo + atacado → escala qualificado p/ fechar atacado.
    state = SessionState(
        collected=Collected(
            perfil="lojista",
            cnpj="12.345.678/0001-90",
            ja_trabalha_motos=True,
            quantidade_unidades=10,
        )
    )
    upd = StateUpdate(topics=["revenda_atacado"], collected=Collected(perfil="lojista"))
    out = guards.apply_guards(state, upd, "fechou, quais os valores?")
    assert out.terminal_reason == "qualificado_handoff"


# --- 7.3 anti-invenção ---


def test_is_model_available():
    assert guards.is_model_available({"disponivel": True, "status": "ATIVO"})
    assert not guards.is_model_available({"disponivel": False, "status": "ATIVO"})
    assert not guards.is_model_available({"disponivel": True, "status": "INATIVO"})
    assert not guards.is_model_available(None)


def test_validate_inventory_ids_filters_unknown():
    d = {"acao": "mostrar_card", "external_id": "fantasma", "modelo_selecionado": "Zzz"}
    out = guards.validate_inventory_ids(d, {"x11", "x13"})
    assert out["external_id"] is None
    assert out["modelo_selecionado"] is None
    assert out["acao"] == "nao_mostrar"  # degradou sem ID válido


def test_validate_inventory_ids_keeps_valid():
    d = {"acao": "mostrar_card", "external_id": "x11", "modelo_selecionado": "X11"}
    out = guards.validate_inventory_ids(d, {"x11"})
    assert out["external_id"] == "x11"
    assert out["acao"] == "mostrar_card"


# --- 7.4 identidade IA ---


def test_ai_identity_admits_when_asked():
    state = SessionState(ai_identity_asked_count=2)
    assert guards.should_admit_ai_identity(state)


def test_apply_guards_ai_identity_on_delta():
    state = SessionState(collected=Collected(perfil="consumidor_final"))
    upd = StateUpdate(
        ai_identity_asked_count_delta=1, collected=Collected(perfil="consumidor_final")
    )
    out = guards.apply_guards(state, upd, "você é robô?")
    assert out.ai_identity_text == guards.AI_IDENTITY_TEXT
