"""Fase 7 — handoff para Priscila (PRD §9): remove tag + nota + workflow."""
from __future__ import annotations

import structlog

from veltron_agent.agent.schemas import SessionState
from veltron_agent.config import settings
from veltron_agent.ghl import contacts, workflows
from veltron_agent.metrics import HANDOFF_TOTAL, QUALIFICADOS_TOTAL
from veltron_agent.tools.terminal import build_consolidated_note

log = structlog.get_logger(__name__)


async def encaminhar_para_priscila(
    contact_id: str,
    state: SessionState,
    *,
    terminal_reason: str,
    handoff_reason: str | None = None,
    phone: str | None = None,
    resumo: str = "",
) -> None:
    """1) remove tag agente-ia (agente cala) 2) nota consolidada 3) workflow.

    Tolerante a falha parcial: cada passo é defensivo p/ não travar o turno.
    """
    nota = build_consolidated_note(
        state,
        terminal_reason=terminal_reason,
        handoff_reason=handoff_reason,
        phone=phone,
        resumo=resumo,
    )

    # 1) Remove tag — agente para de responder este contato.
    try:
        await contacts.remove_tag(contact_id, settings.ghl_tag_agent_gate)
    except Exception as e:  # noqa: BLE001
        log.error("handoff_remove_tag_failed", contact_id=contact_id, error=str(e))

    # 2) Nota consolidada no contato.
    try:
        await contacts.add_note(contact_id, nota)
    except Exception as e:  # noqa: BLE001
        log.error("handoff_add_note_failed", contact_id=contact_id, error=str(e))

    # 3) Workflow de handoff → notifica Priscila.
    try:
        await workflows.add_to_workflow(contact_id, settings.ghl_handoff_workflow_id)
    except Exception as e:  # noqa: BLE001
        log.error("handoff_workflow_failed", contact_id=contact_id, error=str(e))

    HANDOFF_TOTAL.labels(reason=terminal_reason).inc()
    if terminal_reason == "qualificado_handoff":
        QUALIFICADOS_TOTAL.labels(perfil=state.collected.perfil or "desconhecido").inc()
    log.info("handoff_done", contact_id=contact_id, terminal_reason=terminal_reason)
