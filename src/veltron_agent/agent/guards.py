"""Fase 5 — guards críticos determinísticos (PRD §7). Não dependem do LLM.

Dupla camada: reforçados no prompt da Vera E garantidos aqui no código.
- 7.1 Endereço do galpão → SUPREMO, força handoff, nunca revela endereço.
- 7.2 Preço por perfil (varejo/atacado/None).
- 7.3 Anti-invenção (disponível/specs + blindagem de ID).
- 7.4 Identidade IA.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from unidecode import unidecode

from veltron_agent.agent.schemas import SessionState, StateUpdate, compute_missing

# --- Textos seguros canned (PRD §6.1/6.2/6.6) ---

SAFE_ENDERECO = (
    "Nós trabalhamos com atendimento organizado por horário e disponibilidade. "
    "Para te orientar certinho sobre retirada, visita ou entrega, vou passar seu "
    "atendimento para uma pessoa da equipe."
)
SAFE_LOTE_ACABOU = (
    "Esse lote já acabou no momento. Estamos aguardando o próximo lote, ainda sem "
    "previsão confirmada."
)
SAFE_SEM_CONFIRMACAO = (
    "Não tenho essa confirmação agora, mas vou encaminhar para a equipe verificar "
    "certinho para você."
)
AI_IDENTITY_TEXT = (
    "Sou um assistente da equipe Veltron e estou aqui para te ajudar com as "
    "informações iniciais. Se precisar, também posso te encaminhar para uma pessoa "
    "do time."
)


def _norm(text: str) -> str:
    return unidecode(str(text or "")).lower()


# --- 7.1 Endereço do galpão (SUPREMO) ---

ENDERECO_KEYWORDS = (
    "onde fica",
    "onde voces ficam",
    "endereco",
    "posso ir",
    "posso ir ai",
    "loja fisica",
    "buscar ai",
    "retirar onde",
    "test ride",
    "test-ride",
    "ir ver",
    "ver a moto",
    "ver pessoalmente",
    "visitar",
    "qual o local",
    "onde retiro",
)


def detect_endereco_intent(text: str) -> bool:
    """Keyword detector p/ pedido de endereço/visita/retirada."""
    t = _norm(text)
    return any(k in t for k in ENDERECO_KEYWORDS)


@dataclass
class EnderecoGuard:
    triggered: bool = False
    terminal_reason: str | None = None
    handoff_reason: str | None = None
    safe_text: str | None = None


def endereco_guard(update: StateUpdate, user_text: str = "") -> EnderecoGuard:
    """Se topic endereco_galpao OU keyword → força handoff, nunca revela endereço."""
    triggered = "endereco_galpao" in update.topics or detect_endereco_intent(user_text)
    if not triggered:
        return EnderecoGuard()
    return EnderecoGuard(
        triggered=True,
        terminal_reason="handoff_solicitado",
        handoff_reason="pediu endereço/visita/retirada",
        safe_text=SAFE_ENDERECO,
    )


# --- 7.2 Preço por perfil ---

PriceVisibility = Literal["varejo", "atacado", "nenhum"]


@dataclass
class PriceDecision:
    visibility: PriceVisibility
    handoff: bool = False
    handoff_reason: str | None = None


def price_visibility(
    perfil: str | None,
    *,
    modelo_confirmado: bool = False,
    negociacao: bool = False,
) -> PriceDecision:
    """Qual preço pode ser exposto conforme perfil (PRD §7.2)."""
    if negociacao:
        return PriceDecision("nenhum", handoff=True, handoff_reason="negociação de preço")
    if perfil is None:
        return PriceDecision("nenhum")  # qualifica perfil primeiro
    if perfil == "lojista":
        if modelo_confirmado:
            return PriceDecision("atacado")
        return PriceDecision("nenhum")
    return PriceDecision("varejo")  # consumidor_final


# --- 7.3 Anti-invenção (estoque/specs + blindagem de ID) ---


def is_model_available(model: dict[str, Any] | None) -> bool:
    """True só se o modelo existe e está marcado disponível/ATIVO na base."""
    if not model:
        return False
    return bool(model.get("disponivel")) and str(model.get("status", "")).upper() == "ATIVO"


def validate_inventory_ids(
    decision: dict[str, Any], valid_ids: set[str]
) -> dict[str, Any]:
    """Blindagem de ID (espelha AMC `_validate_inventory_decision`).

    Filtra external_id inexistente; degrada `mostrar_card_*`/`modelo_selecionado`
    sem ID válido para `nao_mostrar`. Anti-alucinação de modelo.
    """
    d = dict(decision)
    valid_norm = {_norm(v) for v in valid_ids}

    ext = d.get("external_id")
    if ext is not None and _norm(ext) not in valid_norm:
        d["external_id"] = None

    sel = d.get("modelo_selecionado")
    if sel and _norm(sel) not in valid_norm:
        d["modelo_selecionado"] = None

    acao = d.get("acao")
    if isinstance(acao, str) and acao.startswith("mostrar") and not d.get("external_id"):
        d["acao"] = "nao_mostrar"
    return d


# --- 7.4 Identidade IA ---


def should_admit_ai_identity(state: SessionState, threshold: int = 2) -> bool:
    """Admite ser assistente só se questionado (count atingiu o limiar)."""
    return state.ai_identity_asked_count >= threshold


# --- Agregador ---


@dataclass
class GuardOutcome:
    """Resultado consolidado dos guards aplicados a um turno."""

    terminal_reason: str | None = None
    handoff_reason: str | None = None
    forced_text: str | None = None
    price: PriceDecision | None = None
    ai_identity_text: str | None = None
    topics_forced: list[str] = field(default_factory=list)


def apply_guards(
    state: SessionState,
    update: StateUpdate,
    user_text: str = "",
    *,
    ai_identity_threshold: int = 2,
) -> GuardOutcome:
    """Roda os guards determinísticos na ordem de prioridade. Endereço é supremo."""
    out = GuardOutcome()

    # 7.1 endereço — supremo, curto-circuita o resto (handoff imediato).
    eg = endereco_guard(update, user_text)
    if eg.triggered:
        out.terminal_reason = eg.terminal_reason
        out.handoff_reason = eg.handoff_reason
        out.forced_text = eg.safe_text
        out.topics_forced = ["endereco_galpao"]
        return out

    # 7.4 identidade IA — se perguntaram, admite com a frase transparente.
    asked_now = update.ai_identity_asked_count_delta > 0
    if asked_now or should_admit_ai_identity(state, ai_identity_threshold):
        out.ai_identity_text = AI_IDENTITY_TEXT

    # 7.2 preço por perfil.
    perfil = update.collected.perfil or state.collected.perfil
    fora_escopo = "fora_escopo" in update.topics
    atacado = "revenda_atacado" in update.topics
    out.price = price_visibility(
        perfil,
        modelo_confirmado=update.collected.modelo_interesse_confirmado
        or state.collected.modelo_interesse_confirmado,
        negociacao=fora_escopo,  # fora de escopo → handoff imediato.
    )
    # Atacado/revenda: qualifica o lojista ANTES de escalar (opção 2).
    if atacado and not fora_escopo:
        if perfil == "lojista" and not compute_missing(state.collected):
            # Funil lojista completo → escala qualificado p/ Priscila fechar atacado.
            out.terminal_reason = out.terminal_reason or "qualificado_handoff"
            out.handoff_reason = out.handoff_reason or "fechar condição de atacado"
        else:
            # Ainda qualificando: suprime preço (consultar), segue o funil sem escalar.
            out.price = PriceDecision("nenhum")
    if out.price.handoff:
        out.terminal_reason = out.terminal_reason or "handoff_solicitado"
        out.handoff_reason = out.handoff_reason or out.price.handoff_reason

    return out
