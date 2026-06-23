"""Fase 5 — planner determinístico: escolhe o próximo campo a perguntar.

Ordem PRIORITY Veltron (consumidor) ou ramo lojista. Anti-repetição via lista
`asked` (campos já perguntados). A redação da pergunta é da Vera; o planner só
decide QUAL campo avançar o funil.
"""
from __future__ import annotations

from veltron_agent.agent.schemas import SessionState, compute_missing

# Sugestão de pergunta por campo (Vera reescreve no tom; isto é fallback/guia).
QUESTION_HINTS: dict[str, str] = {
    "perfil": "É para uso próprio ou você trabalha com revenda?",
    "finalidade": "Vai usar mais para trabalho, lazer ou uso do dia a dia?",
    "modelo_interesse": "Já tem algum modelo em mente ou quer uma indicação?",
    "modelo_interesse_confirmado": "Fechamos nesse modelo então?",
    "forma_pagamento": "Pretende pagar no Pix ou no cartão?",
    "cidade": "Você é de qual cidade?",
    "nome": "Como é seu nome?",
    "cnpj": "Tem CNPJ para a condição de lojista?",
    "ja_trabalha_motos": "Você já trabalha com motos elétricas?",
    "quantidade_unidades": "Quantas unidades você pretende levar?",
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
