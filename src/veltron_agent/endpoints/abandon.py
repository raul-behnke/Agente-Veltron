"""Fase 7 — fecha sessão por abandono (CRM trata follow-up). PRD §12."""
from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends

from veltron_agent.agent.schemas import SessionState
from veltron_agent.db import sessions
from veltron_agent.metrics import ABANDONED_TOTAL
from veltron_agent.security import require_secret

log = structlog.get_logger(__name__)
router = APIRouter()


@router.post("/sessions/{contact_id}/abandon", dependencies=[Depends(require_secret)])
async def abandon(contact_id: str) -> dict:
    """Marca terminal_reason=abandonado (sem nota/workflow de handoff)."""
    orm = await sessions.load(contact_id)
    if orm is None:
        return {"status": "not_found", "contact_id": contact_id}
    if orm.terminal_reason:
        return {"status": "already_terminal", "reason": orm.terminal_reason}

    state = SessionState(**orm.state) if orm.state else SessionState()
    state.terminal_reason = "abandonado"
    orm.state = state.model_dump()
    orm.terminal_reason = "abandonado"
    await sessions.save(orm)
    ABANDONED_TOTAL.inc()
    log.info("session_abandoned", contact_id=contact_id)
    return {"status": "abandoned", "contact_id": contact_id}
