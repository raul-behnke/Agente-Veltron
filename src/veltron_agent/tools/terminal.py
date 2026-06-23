"""Fase 7 — razões terminais + nota consolidada de handoff (PRD §9.2)."""
from __future__ import annotations

from veltron_agent.agent.schemas import SessionState

TERMINAL_REASONS = {
    "qualificado_handoff",  # funil ok + lead quente → Priscila
    "handoff_solicitado",   # pediu humano/endereço/desconto/atacado/fora-escopo
    "handoff_erro",         # falha técnica (updater/team) → escala defensivo
    "abandonado",           # sessão fechada por inatividade
}


def build_consolidated_note(
    state: SessionState,
    *,
    terminal_reason: str,
    handoff_reason: str | None = None,
    phone: str | None = None,
    resumo: str = "",
) -> str:
    """Nota consolidada no contato GHL (formato §7.3 PRD original, adaptado)."""
    c = state.collected
    linhas = [
        f"[VELTRON] Qualificação — {terminal_reason}",
        f"Lead: {c.nome or '-'}        Telefone: {phone or '-'}",
        f"Perfil: {c.perfil or '-'}   Finalidade: {c.finalidade or '-'}",
        f"Modelo de interesse: {c.modelo_interesse or '-'}"
        f" ({'confirmado' if c.modelo_interesse_confirmado else 'não confirmado'})",
        f"Pagamento: {c.forma_pagamento or '-'}     Cidade: {c.cidade or '-'}",
    ]
    if c.perfil == "lojista":
        linhas.append(
            f"(lojista) CNPJ: {c.cnpj or '-'} | já trabalha c/ motos: "
            f"{c.ja_trabalha_motos if c.ja_trabalha_motos is not None else '-'} | "
            f"qtd unidades: {c.quantidade_unidades or '-'}"
        )
    linhas.append(f"Motivo do handoff: {handoff_reason or terminal_reason}")
    if resumo:
        linhas.append(f"Resumo: {resumo}")
    return "\n".join(linhas)
