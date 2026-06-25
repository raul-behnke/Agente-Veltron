"""Fase 6 — orquestração do time: detect_inventory_signal + run_team_turn.

Dois agentes sequenciais (sem AGNO Team Coordinate): ModeloExpert (condicional)
→ Vera (sempre). Guard de endereço curto-circuita. Preço por perfil suprime
cards enquanto o perfil não está definido.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from unidecode import unidecode

from veltron_agent.agent import question_planner as qp
from veltron_agent.agent import templates
from veltron_agent.agent.guards import GuardOutcome
from veltron_agent.agent.schemas import SessionState, StateUpdate
from veltron_agent.config import settings
from veltron_agent.team import editor, inventory_expert, vera
from veltron_agent.team.schemas import BubbleSequence, InventoryDecision

_INVENTORY_TOPICS = {"ver_outros_modelos", "pedido_foto", "pedido_video"}


def detect_inventory_signal(
    state: SessionState,
    update: StateUpdate,
    user_text: str,
    model_names: list[str],
) -> bool:
    """Determinístico: dispara o ModeloExpert."""
    if update.intent == "apresentar":
        return True
    if _INVENTORY_TOPICS & set(update.topics):
        return True
    if not state.greeted and state.modelo_origem:
        return True
    # Proativo: só após qualificar perfil E finalidade (1-2 respostas reais),
    # e se o lineup ainda não foi apresentado.
    perfil = update.collected.perfil or state.collected.perfil
    finalidade = update.collected.finalidade or state.collected.finalidade
    if perfil and finalidade and not state.lineup_apresentado:
        return True
    low = unidecode(user_text or "").lower()
    return any(unidecode(n).lower() in low for n in model_names if n)


@dataclass
class TurnResult:
    bubbles: list[str] = field(default_factory=list)
    cards: list[str] = field(default_factory=list)
    fotos: list[str] = field(default_factory=list)
    videos: list[str] = field(default_factory=list)
    decision: InventoryDecision | None = None


async def run_team_turn(
    *,
    state: SessionState,
    update: StateUpdate,
    user_text: str,
    inventory: list[dict[str, Any]],
    guard_outcome: GuardOutcome,
    faq_yaml: str = "",
    historico_recente: str = "",
) -> TurnResult:
    """Gera a resposta ao lead. Endereço (forced_text) curto-circuita o time."""
    # Guard de endereço supremo: responde só o texto seguro, sem cards.
    if guard_outcome.forced_text:
        return TurnResult(bubbles=[guard_outcome.forced_text])

    perfil = update.collected.perfil or state.collected.perfil
    finalidade = update.collected.finalidade or state.collected.finalidade

    decision: InventoryDecision | None = None
    cards: list[str] = []
    fotos: list[str] = []
    videos: list[str] = []

    signal = detect_inventory_signal(
        state, update, user_text, [m["modelo"] for m in inventory]
    )
    # Mostra modelos quando há sinal E perfil é conhecido. O preço é por perfil
    # no template (consumidor→varejo, lojista→"consultar"), nunca vaza.
    if signal and perfil:
        decision = await inventory_expert.run_inventory_expert(
            inventory=inventory, perfil=perfil, context=user_text, finalidade=finalidade
        )
        # Recomendação consultiva (mostrar_card + recomendacoes) → Vera apresenta
        # por TEXTO, sem ficha-template. Lista (revenda/visão geral) → template
        # enxuto. Ficha focada (lead pede specs de 1 modelo, SEM recomendação) →
        # card estruturado determinístico (emoji/quebras de linha).
        ficha_focada = decision.action == "mostrar_card" and not decision.recomendacoes
        if decision.action == "mostrar_lista" or ficha_focada:
            cards = inventory_expert.render_cards_from_decision(decision, inventory, perfil)
        fotos, videos = inventory_expert.collect_media(decision, inventory)

    recomendados = _modelos_recomendados(decision, inventory, perfil)
    # "Apresentando modelos" = tem card/mídia OU recomendações consultivas no texto.
    has_cards = bool(cards or fotos or videos or recomendados)

    next_field = qp.plan_next_question(state)
    foco = _modelo_em_foco(state, update, user_text, inventory, perfil)
    seq = await vera.run_vera(
        state_summary=_state_summary(state, update),
        has_cards=has_cards,
        faq_yaml=faq_yaml,
        next_question_hint=qp.question_hint(next_field),
        identity_text=guard_outcome.ai_identity_text,
        already_greeted=state.greeted,
        tom_turno=_tom_turno(update.sentiment),
        last_user_text=user_text,
        modelo_em_foco=foco,
        modelos_recomendados=recomendados,
    )
    # 2º passe: editor de estilo (humaniza, anti-papagaio). Estilo only, nunca fato.
    seq = await editor.run_editor(
        rascunho=seq,
        last_user_text=user_text,
        historico_recente=historico_recente,
        modelo_em_foco=foco,
        modelos_recomendados=recomendados,
        has_cards=has_cards,
        faq_yaml=faq_yaml,
        sentiment=update.sentiment,
        already_greeted=state.greeted,
    )
    # Rede determinística final (corta o que o editor deixar passar).
    seq = vera.enforce_card_contract(seq, has_cards)
    seq = vera.enforce_no_repeat_greeting(seq, state.greeted)

    return TurnResult(
        bubbles=_compose_bubbles(seq, cards),
        cards=cards,
        fotos=fotos,
        videos=videos,
        decision=decision,
    )


def _compose_bubbles(seq: BubbleSequence, cards: list[str]) -> list[str]:
    """Intercala: abertura da Vera, cards, depois fechamento (pergunta)."""
    vera_bubbles = seq.to_bubbles(settings.responder_max_bubbles)
    if not cards:
        return vera_bubbles
    # abertura (se houver) + cards + fechamento, respeitando o limite total.
    out: list[str] = []
    if seq.abertura:
        out.append(seq.abertura.strip())
    out.extend(cards)
    if seq.fechamento.strip():
        out.append(seq.fechamento.strip())
    return out


def _tom_turno(sentiment: str) -> str:
    """Mapeia sentimento → tom da Vera (espelha dispatch_deterministic)."""
    if sentiment in ("negativo", "irritado"):
        return "cauteloso"
    if sentiment == "positivo":
        return "entusiasmado"
    return "neutro"


def _resolve_focus_model(
    state: SessionState,
    update: StateUpdate,
    user_text: str,
    inventory: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Modelo em foco: citado na msg > modelo_interesse coletado. None se nenhum."""
    low = unidecode(user_text or "").lower()
    for m in inventory:
        nome = m.get("modelo") or ""
        if nome and unidecode(nome).lower() in low:
            return m
    mi = update.collected.modelo_interesse or state.collected.modelo_interesse
    if mi:
        mi_norm = unidecode(mi).lower()
        for m in inventory:
            if unidecode(m.get("modelo") or "").lower() == mi_norm:
                return m
    return None


def _modelo_em_foco(
    state: SessionState,
    update: StateUpdate,
    user_text: str,
    inventory: list[dict[str, Any]],
    perfil: str | None,
) -> dict[str, Any] | None:
    """Ficha (preço por perfil + specs) do modelo em foco, p/ Vera responder.

    Preço SEMPRE presente (consumidor/None→varejo, lojista→atacado ou "consultar"),
    pra Vera nunca inventar valor. Fonte de verdade — usa os números EXATOS da base.
    """
    m = _resolve_focus_model(state, update, user_text, inventory)
    if not m:
        return None
    return {
        "modelo": m.get("modelo"),
        "preco": templates._fmt_price(templates.price_for_profile(m, perfil)),
        "cores": m.get("cores") or [],
        "ficha_tecnica": m.get("ficha_tecnica") or {},
    }


def _modelos_recomendados(
    decision: InventoryDecision | None,
    inventory: list[dict[str, Any]],
    perfil: str | None,
) -> list[dict[str, Any]]:
    """Recomendações consultivas p/ Vera enquadrar: modelo + preço + porquê + ficha."""
    if not decision or not decision.recomendacoes:
        return []
    by_id = {m["id"].lower(): m for m in inventory}
    out: list[dict[str, Any]] = []
    for r in decision.recomendacoes:
        m = by_id.get(r.id.lower())
        if not m:
            continue
        out.append({
            "modelo": m.get("modelo"),
            "preco": templates._fmt_price(templates.price_for_profile(m, perfil)),
            "motivo": r.motivo,
            "ficha_tecnica": m.get("ficha_tecnica") or {},
        })
    return out


def _state_summary(state: SessionState, update: StateUpdate) -> dict[str, Any]:
    return {
        "stage": update.stage,
        "perfil": (update.collected.perfil or state.collected.perfil),
        "modelo_interesse": (
            update.collected.modelo_interesse or state.collected.modelo_interesse
        ),
        "sentiment": update.sentiment,
        "intent": update.intent,
    }
