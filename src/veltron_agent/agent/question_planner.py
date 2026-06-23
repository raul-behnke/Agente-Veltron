"""Fase 5 — planner determinístico: escolhe o próximo campo a perguntar.

Ordem PRIORITY Veltron (consumidor) ou ramo lojista. Anti-repetição via lista
`asked` (campos já perguntados). A redação da pergunta é da Vera; o planner só
decide QUAL campo avançar o funil.
"""
from __future__ import annotations

from veltron_agent.agent.schemas import SessionState, compute_missing

# Sugestão de pergunta por campo (Vera reescreve no tom; isto é fallback/guia).
# Assunto da próxima pergunta (Vera reescreve no tom dela, de forma natural).
QUESTION_HINTS: dict[str, str] = {
    "perfil": "é pra ele mesmo usar ou pra revender",
    "finalidade": "se vai usar pra trabalho, lazer ou no dia a dia",
    "modelo_interesse": "se ele já tem algum modelo no radar ou quer indicação",
    "modelo_interesse_confirmado": "se fecha nesse modelo mesmo",
    "forma_pagamento": "como prefere pagar (Pix ou cartão)",
    "cidade": "de qual cidade ele é",
    "nome": "o nome dele",
    "cnpj": "se ele tem CNPJ pra condição de lojista",
    "ja_trabalha_motos": "se já trabalha com motos elétricas",
    "quantidade_unidades": "quantas unidades pretende levar",
}


def push_asked_field(asked: list[str], field: str) -> list[str]:
    """Registra campo perguntado, sem duplicar, preservando ordem."""
    if field in asked:
        return list(asked)
    return [*asked, field]


def plan_next_question(
    state: SessionState, asked: list[str] | None = None
) -> str | None:
    """Próximo campo a perguntar. Pula os já perguntados; se todos já foram,
    re-pergunta o primeiro faltante. None quando nada falta (funil completo)."""
    missing = compute_missing(state.collected)
    if not missing:
        return None
    asked = asked or []
    for f in missing:
        if f not in asked:
            return f
    return missing[0]  # todos já perguntados → re-pergunta o de maior prioridade


def question_hint(field: str | None) -> str | None:
    """Texto-guia da pergunta (Vera reescreve)."""
    if field is None:
        return None
    return QUESTION_HINTS.get(field)


def funnel_complete(state: SessionState) -> bool:
    """True quando não falta nenhum campo prioritário."""
    return not compute_missing(state.collected)
