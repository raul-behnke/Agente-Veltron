"""Fase 6 — time (ModeloExpert + Vera + runner). LLM mockado por schema."""
from __future__ import annotations

import json
import pathlib

from veltron_agent import llm
from veltron_agent.agent.guards import GuardOutcome, PriceDecision
from veltron_agent.agent.schemas import Collected, SessionState, StateUpdate
from veltron_agent.team import inventory_expert, runner, vera
from veltron_agent.team.schemas import BubbleSequence, InventoryDecision, Recomendacao

STOCK = json.loads(
    (pathlib.Path(__file__).parent / "fixtures" / "stock_mini.json").read_text()
)["modelos"]
# normaliza ids p/ minúsculo já vem do fixture; adiciona fotos p/ teste de mídia
for m in STOCK:
    m.setdefault("fotos", [])
    m.setdefault("videos", [])
STOCK[0]["fotos"] = ["https://cdn/x11.jpg"]


def _mock_llm(monkeypatch, *, decision=None, bubbles=None):
    async def fake_parse(*, model, schema, system, user, component, temperature):
        if schema is InventoryDecision:
            return decision or InventoryDecision(action="nao_mostrar")
        if schema is BubbleSequence:
            return bubbles or BubbleSequence(fechamento="É pra uso próprio ou revenda?")
        raise AssertionError(f"schema inesperado: {schema}")

    monkeypatch.setattr(llm, "parse_structured", fake_parse)


# --- detect_inventory_signal ---


def test_signal_on_intent_apresentar():
    assert runner.detect_inventory_signal(
        SessionState(), StateUpdate(intent="apresentar"), "", ["X11"]
    )


def test_signal_on_topic():
    assert runner.detect_inventory_signal(
        SessionState(), StateUpdate(topics=["pedido_foto"]), "", ["X11"]
    )


def test_signal_on_model_keyword():
    assert runner.detect_inventory_signal(
        SessionState(), StateUpdate(), "queria saber da x11", ["X11", "X14"]
    )


def test_no_signal_generic():
    assert not runner.detect_inventory_signal(
        SessionState(), StateUpdate(), "bom dia", ["X11"]
    )


def test_signal_proativo_perfil_e_finalidade():
    # Perfil E finalidade definidos → apresenta proativo.
    st = SessionState(collected=Collected(perfil="consumidor_final", finalidade="trabalho"))
    assert runner.detect_inventory_signal(st, StateUpdate(), "quero uma scooter", ["X11"])


def test_no_signal_so_perfil_sem_finalidade():
    # Só perfil, sem finalidade → ainda qualifica, NÃO apresenta cedo.
    st = SessionState(collected=Collected(perfil="consumidor_final"))
    assert not runner.detect_inventory_signal(st, StateUpdate(), "pra mim", ["X11"])


def test_modelo_em_foco_por_keyword_traz_preco():
    nome = STOCK[0]["modelo"]
    st = SessionState(collected=Collected(perfil="consumidor_final"))
    foco = runner._modelo_em_foco(
        st, StateUpdate(), f"quanto faz essa {nome}?", STOCK, "consumidor_final"
    )
    assert foco and foco["modelo"] == nome
    assert "preco" in foco and foco["preco"].startswith("R$")
    assert "ficha_tecnica" in foco


def test_modelo_em_foco_lojista_preco_atacado():
    # Lojista vê preço de atacado quando existe; sem atacado seria "consultar".
    m = STOCK[0]
    nome = m["modelo"]
    st = SessionState(collected=Collected(perfil="lojista"))
    foco = runner._modelo_em_foco(st, StateUpdate(), f"{nome} no atacado?", STOCK, "lojista")
    esperado = "consultar" if m.get("preco_atacado") is None else "R$"
    assert foco and esperado in foco["preco"]


def test_modelo_em_foco_perfil_none_traz_preco_varejo():
    # Perfil desconhecido → preço varejo presente (anti-alucinação de preço).
    m = STOCK[0]
    nome = m["modelo"]
    foco = runner._modelo_em_foco(SessionState(), StateUpdate(), f"quanto a {nome}?", STOCK, None)
    esperado = f"R$ {m['preco_varejo']:,.0f}".replace(",", ".")
    assert foco and foco["preco"] == esperado


def test_modelo_em_foco_none_sem_modelo():
    st = SessionState(collected=Collected(perfil="consumidor_final"))
    assert runner._modelo_em_foco(st, StateUpdate(), "bom dia", STOCK, "consumidor_final") is None


def test_no_signal_apos_lineup_apresentado():
    # Já apresentou o lineup → não re-apresenta em turno genérico.
    st = SessionState(
        collected=Collected(perfil="consumidor_final", finalidade="trabalho"),
        lineup_apresentado=True,
    )
    assert not runner.detect_inventory_signal(st, StateUpdate(), "ok obrigado", ["X11"])


# --- validate_inventory_decision (blindagem) ---


def test_validate_filters_unknown_ids():
    d = InventoryDecision(action="mostrar_card", modelos_selecionados=["x11", "fantasma"])
    out = inventory_expert.validate_inventory_decision(d, {"x11", "x14"})
    assert out.modelos_selecionados == ["x11"]
    assert out.action == "mostrar_card"


def test_validate_degrades_when_no_valid_id():
    d = InventoryDecision(action="mostrar_card", modelos_selecionados=["fantasma"])
    out = inventory_expert.validate_inventory_decision(d, {"x11"})
    assert out.action == "nao_mostrar"


def test_validate_degrades_foto_without_id():
    d = InventoryDecision(action="enviar_foto", enviar_fotos_de=["zzz"])
    out = inventory_expert.validate_inventory_decision(d, {"x11"})
    assert out.action == "nao_mostrar"


# --- render + media ---


def test_render_cards_price_by_profile():
    d = InventoryDecision(action="mostrar_card", modelos_selecionados=["x11"])
    cards = inventory_expert.render_cards_from_decision(d, STOCK, "consumidor_final")
    assert any("R$ 6.990" in c for c in cards)


def test_collect_media():
    d = InventoryDecision(action="enviar_foto", enviar_fotos_de=["x11"])
    fotos, videos = inventory_expert.collect_media(d, STOCK)
    assert fotos == ["https://cdn/x11.jpg"]
    assert videos == []


# --- consultivo: recomendações + finalidade ---


def test_validate_sincroniza_recomendacoes_em_selecionados():
    mid = STOCK[0]["id"]
    d = InventoryDecision(
        action="mostrar_card",
        recomendacoes=[Recomendacao(id=mid, motivo="aguenta 200kg"),
                       Recomendacao(id="fantasma", motivo="x")],
    )
    out = inventory_expert.validate_inventory_decision(d, {m["id"] for m in STOCK})
    # filtra id inválido e deriva modelos_selecionados das recomendações válidas.
    assert [r.id for r in out.recomendacoes] == [mid]
    assert out.modelos_selecionados == [mid]
    assert out.action == "mostrar_card"


def test_modelos_recomendados_traz_motivo_preco_ficha():
    mid = STOCK[0]["id"]
    dec = InventoryDecision(
        action="mostrar_card", modelos_selecionados=[mid],
        recomendacoes=[Recomendacao(id=mid, motivo="ideal pra entrega")],
    )
    recs = runner._modelos_recomendados(dec, STOCK, "consumidor_final")
    assert len(recs) == 1
    r = recs[0]
    assert r["motivo"] == "ideal pra entrega"
    assert r["preco"].startswith("R$")
    assert r["ficha_tecnica"]


def test_expert_prompt_inclui_finalidade_e_ficha():
    user = inventory_expert._build_user_prompt(STOCK, "consumidor_final", "trabalho", "ctx")
    assert "FINALIDADE DO LEAD: trabalho" in user
    assert "ficha_tecnica" in user


# --- run_inventory_expert retry/fallback ---


async def test_expert_fallback_on_failure(monkeypatch):
    async def boom(**kwargs):
        raise RuntimeError("api down")

    monkeypatch.setattr(llm, "parse_structured", boom)
    out = await inventory_expert.run_inventory_expert(
        inventory=STOCK, perfil="consumidor_final", context="x11"
    )
    assert out.action == "nao_mostrar"
    assert "falha_expert" in out.motivo


async def test_run_team_turn_lojista_recomenda_via_texto(monkeypatch):
    # mostrar_card → consultivo por TEXTO (sem ficha-template). Vera apresenta.
    mid = STOCK[0]["id"]
    _mock_llm(
        monkeypatch,
        decision=InventoryDecision(
            action="mostrar_card",
            recomendacoes=[Recomendacao(id=mid, motivo="aguenta bastante peso")],
        ),
        bubbles=BubbleSequence(fechamento="Qual te interessou?"),
    )
    state = SessionState(greeted=True, collected=Collected(perfil="lojista"))
    update = StateUpdate(intent="apresentar", collected=Collected(perfil="lojista"))
    guard = GuardOutcome(price=PriceDecision("nenhum"))
    res = await runner.run_team_turn(
        state=state, update=update, user_text="quero ver os modelos",
        inventory=STOCK, guard_outcome=guard,
    )
    # Recomendação NÃO vira ficha-template; Vera apresenta (bolhas mockadas presentes).
    assert not res.cards
    assert "Qual te interessou?" in res.bubbles


# --- Vera contrato anti-mentira ---


def test_violates_card_contract():
    assert vera.violates_card_contract("separei umas opções pra você", has_cards=False)
    assert not vera.violates_card_contract("separei umas opções", has_cards=True)


def test_enforce_card_contract_strips_lies():
    seq = BubbleSequence(
        abertura="Olha essas opções!",
        bolhas_extras=["Boa pergunta", "veja os modelos abaixo"],
        fechamento="É pra uso próprio?",
    )
    clean = vera.enforce_card_contract(seq, has_cards=False)
    assert clean.abertura is None
    assert clean.bolhas_extras == ["Boa pergunta"]
    assert clean.fechamento == "É pra uso próprio?"


# --- Vera saudação não repete ---


def test_is_greeting():
    assert vera._is_greeting("Olá! Como posso ajudar?")
    assert vera._is_greeting("Bom dia, tudo bem?")
    assert not vera._is_greeting("Qual modelo você prefere?")


def test_enforce_no_repeat_greeting_strips_when_greeted():
    seq = BubbleSequence(
        abertura="Olá! Como posso ajudar você hoje?",
        bolhas_extras=["Boa escolha"],
        fechamento="Já tem um modelo em mente?",
    )
    clean = vera.enforce_no_repeat_greeting(seq, already_greeted=True)
    assert clean.abertura is None
    assert clean.fechamento == "Já tem um modelo em mente?"  # pergunta preservada


def test_enforce_no_repeat_greeting_keeps_on_first_turn():
    seq = BubbleSequence(abertura="Olá! Bem-vindo à Veltron.", fechamento="É pra trabalho?")
    clean = vera.enforce_no_repeat_greeting(seq, already_greeted=False)
    assert clean.abertura == "Olá! Bem-vindo à Veltron."  # 1º turno mantém saudação


# --- run_team_turn ---


async def test_team_endereco_short_circuits(monkeypatch):
    _mock_llm(monkeypatch)
    go = GuardOutcome(forced_text="texto seguro de encaminhamento")
    res = await runner.run_team_turn(
        state=SessionState(),
        update=StateUpdate(topics=["endereco_galpao"]),
        user_text="onde fica?",
        inventory=STOCK,
        guard_outcome=go,
    )
    assert res.bubbles == ["texto seguro de encaminhamento"]
    assert res.cards == []


async def test_team_perfil_none_suppresses_cards(monkeypatch):
    _mock_llm(
        monkeypatch,
        decision=InventoryDecision(action="mostrar_card", modelos_selecionados=["x11"]),
    )
    go = GuardOutcome(price=PriceDecision("nenhum"))  # perfil não definido
    res = await runner.run_team_turn(
        state=SessionState(),
        update=StateUpdate(intent="apresentar"),
        user_text="me mostra a x11",
        inventory=STOCK,
        guard_outcome=go,
    )
    assert res.cards == []  # preço bloqueado → sem card


async def test_team_shows_cards_when_varejo(monkeypatch):
    # mostrar_lista (visão geral) ainda renderiza o template enxuto com preço varejo.
    _mock_llm(
        monkeypatch,
        decision=InventoryDecision(action="mostrar_lista"),
        bubbles=BubbleSequence(abertura="Boa!", fechamento="Fechamos nesse?"),
    )
    go = GuardOutcome(price=PriceDecision("varejo"))
    state = SessionState(collected=Collected(perfil="consumidor_final"))
    res = await runner.run_team_turn(
        state=state,
        update=StateUpdate(intent="apresentar", collected=Collected(perfil="consumidor_final")),
        user_text="me mostra a x11",
        inventory=STOCK,
        guard_outcome=go,
    )
    assert any("R$ 6.990" in c for c in res.cards)
    assert "Boa!" in res.bubbles
    assert "Fechamos nesse?" in res.bubbles
