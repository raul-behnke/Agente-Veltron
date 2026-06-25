"""Saudação proativa — lead entrou no workflow (sem msg). Tag-gate + secret."""
from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, Request

from veltron_agent import orchestrator
from veltron_agent.endpoints.inbound import _extract, _is_agent_gated
from veltron_agent.security import require_secret

log = structlog.get_logger(__name__)
router = APIRouter()


@router.post("/greet", dependencies=[Depends(require_secret)])
async def greet(request: Request) -> dict:
    """Dispara a saudação de abertura da Vera para o contato (1x por sessão)."""
    payload = await request.json()
    contact_id, _body, _attachments, phone, tags = _extract(payload)

    if not contact_id:
        return {"status": "ignored", "reason": "no_contact_id"}

    if not await _is_agent_gated(contact_id, tags):
        return {"status": "ignored", "reason": "not_agent_gated"}

    orchestrator.process_greet(contact_id, phone=phone)
    return {"status": "accepted", "contact_id": contact_id}
