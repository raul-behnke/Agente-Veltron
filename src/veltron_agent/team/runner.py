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
from veltron_agent.agent.guards import GuardOutcome
from veltron_agent.agent.schemas import SessionState, StateUpdate
from veltron_agent.config import settings
from veltron_agent.team import inventory_expert, vera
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
) -> TurnResult:
    """Gera a resposta ao lead. Endereço (forced_text) curto-circuita o time."""
    # Guard de endereço supremo: responde só o texto seguro, sem cards.
    if guard_outcome.forced_text:
        return TurnResult(bubbles=[guard_outcome.forced_text])

    perfil = update.collected.perfil or state.collected.perfil
    price = guard_outcome.price
    price_ok = price is not None and price.visibility in ("varejo", "atacado")

    decision: InventoryDecision | None = None
    cards: list[str] = []
    fotos: list[str] = []
    videos: list[str] = []

    signal = detect_inventory_signal(
        state, update, user_text, [m["modelo"] for m in inventory]
    )
    # Só mostra cards se há sinal E o preço pode ser exposto (perfil definido).
    if signal and price_ok:
        decision = await inventory_expert.run_inventory_expert(
            inventory=inventory, perfil=perfil, context=user_text
        )
        cards = inventory_expert.render_cards_from_decision(decision, inventory, perfil)
        fotos, videos = inventory_expert.collect_media(decision, inventory)

    has_cards = bool(cards or fotos or videos)

    next_field = qp.plan_next_question(state)
    seq = await vera.run_vera(
        state_summary=_state_summary(state, update),
        has_cards=has_cards,
        faq_yaml=faq_yaml,
        next_question_hint=qp.question_hint(next_field),
        identity_text=guard_outcome.ai_identity_text,
        already_greeted=state.greeted,
        tom_turno=_tom_turno(update.sentiment),
        last_user_text=user_text,
    )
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
