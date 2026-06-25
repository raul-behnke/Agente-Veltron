"""Fase 4 — schemas de estado do updater (StateUpdate / Collected / SessionState).

PRD §6 [Δ Veltron]. Substitui campos de carro/troca do AMC por domínio scooter.
`perfil` é crítico: define varejo (consumidor_final) vs atacado (lojista).
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

Stage = Literal["abertura", "descoberta", "apresentacao", "fechamento", "fechado"]
Sentiment = Literal["neutro", "positivo", "negativo", "irritado"]
Intent = Literal["qualificar", "duvida", "apresentar", "pedido_humano", "opt_out"]
Topic = Literal[
    "duvida_operacional",
    "ver_outros_modelos",
    "pedido_foto",
    "pedido_video",
    "endereco_galpao",
    "revenda_atacado",
    "fora_escopo",
]
Perfil = Literal["consumidor_final", "lojista"]
Finalidade = Literal["uso_proprio", "trabalho", "lazer", "revenda"]
FormaPagamento = Literal["pix", "cartao", "a_vista", "crediario"]


class Collected(BaseModel):
    nome: str | None = None
    perfil: Perfil | None = None
    finalidade: Finalidade | None = None
    modelo_interesse: str | None = None
    modelo_interesse_confirmado: bool = False
    forma_pagamento: FormaPagamento | None = None
    cidade: str | None = None
    # Ramo lojista (preenchidos só se perfil=lojista):
    cnpj: str | None = None
    ja_trabalha_motos: bool | None = None
    quantidade_unidades: int | None = None


# Ordem PRIORITY do funil (consumidor final).
PRIORITY_FIELDS: tuple[str, ...] = (
    "perfil",
    "finalidade",
    "modelo_interesse",
    "modelo_interesse_confirmado",
    "forma_pagamento",
    "cidade",
    "nome",
)

# Ramo lojista: após perfil=lojista, coleta condição de atacado → handoff.
LOJISTA_FIELDS: tuple[str, ...] = (
    "perfil",
    "cnpj",
    "ja_trabalha_motos",
    "quantidade_unidades",
)

# Campos cujo valor "vazio" legítimo é None (bool False/0 contam como preenchidos).
_NULLABLE_BOOL_INT = {"ja_trabalha_motos", "quantidade_unidades"}


def _is_present(collected: Collected, field: str) -> bool:
    val = getattr(collected, field, None)
    if field == "modelo_interesse_confirmado":
        return val is True
    if field in _NULLABLE_BOOL_INT:
        return val is not None
    return val is not None and val != ""


def compute_missing(collected: Collected) -> tuple[str, ...]:
    """Campos faltantes na ordem PRIORITY. Ramo lojista se perfil=lojista."""
    fields = LOJISTA_FIELDS if collected.perfil == "lojista" else PRIORITY_FIELDS
    return tuple(f for f in fields if not _is_present(collected, f))


class StateUpdate(BaseModel):
    """Saída estruturada do updater (LLM #1) — extração do turno."""

    stage: Stage = "abertura"
    collected: Collected = Field(default_factory=Collected)
    sentiment: Sentiment = "neutro"
    intent: Intent = "qualificar"
    topics: list[Topic] = Field(default_factory=list)
    should_handoff: bool = False
    handoff_reason: str | None = None
    pode_handoff: bool = True
    terminal_reason: str | None = None
    escalacao_pendente_motivo_set: str | None = None
    humano_solicitado_count_delta: int = 0
    ai_identity_asked_count_delta: int = 0
    photo_target_external_id: str | None = None
    video_target_external_id: str | None = None


def _utcnow_iso() -> str:
    return datetime.now(UTC).isoformat()


class SessionState(BaseModel):
    """Estado persistido (JSONB em `sessions.state`). PRD §6."""

    stage: Stage = "abertura"
    greeted: bool = False
    conversation_id: str | None = None
    modelo_origem: str | None = None
    collected: Collected = Field(default_factory=Collected)
    models_shown: list[str] = Field(default_factory=list)
    lineup_apresentado: bool = False
    last_card_external_id: str | None = None
    humano_solicitado_count: int = 0
    ai_identity_asked_count: int = 0
    last_sentiment: Sentiment = "neutro"
    terminal_reason: str | None = None
    escalacao_pendente_motivo: str | None = None
    created_at: str = Field(default_factory=_utcnow_iso)
    updated_at: str = Field(default_factory=_utcnow_iso)

    @property
    def missing(self) -> tuple[str, ...]:
        return compute_missing(self.collected)
