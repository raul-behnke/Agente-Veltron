"""Fase 7 — webhook de entrada (GHL). Tag-gate, áudio, dispatch do turno."""
from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, Request

from veltron_agent import orchestrator
from veltron_agent.audio import whisper
from veltron_agent.config import settings
from veltron_agent.ghl import contacts
from veltron_agent.security import require_secret

log = structlog.get_logger(__name__)
router = APIRouter()

_AUDIO_HINTS = ("audio", "voice", "ptt")
_AUDIO_EXT = (".ogg", ".oga", ".mp3", ".m4a", ".wav", ".opus")


def _extract(payload: dict) -> tuple[str | None, str, list[str], str | None, list[str] | None]:
    """Retorna (contact_id, body, attachments, phone, tags|None)."""
    contact_id = (
        payload.get("contactId")
        or payload.get("contact_id")
        or (payload.get("contact") or {}).get("id")
    )
    msg = payload.get("message") or payload
    body = (msg.get("body") or payload.get("body") or "").strip()
    attachments = msg.get("attachments") or payload.get("attachments") or []
    phone = payload.get("phone") or (payload.get("contact") or {}).get("phone")
    tags = payload.get("tags")
    if tags is None and isinstance(payload.get("contact"), dict):
        tags = payload["contact"].get("tags")
    return contact_id, body, list(attachments), phone, tags


def _is_audio(payload: dict, attachments: list[str]) -> bool:
    mtype = str((payload.get("message") or {}).get("type") or payload.get("type") or "").lower()
    if any(h in mtype for h in _AUDIO_HINTS):
        return True
    return any(str(a).lower().split("?")[0].endswith(_AUDIO_EXT) for a in attachments)


async def _is_agent_gated(contact_id: str, tags: list[str] | None) -> bool:
    """Só responde se o contato tem a tag agente-ia (gate de controle)."""
    gate = settings.ghl_tag_agent_gate.lower()
    # 1) Tag no payload do webhook (rápido).
    if tags and gate in [str(t).lower() for t in tags]:
        return True
    # 2) Fallback: busca tags no contato (payload do GHL nem sempre traz tags).
    try:
        contact = await contacts.get_contact(contact_id)
        ctags = contact.get("tags") or (contact.get("contact") or {}).get("tags") or []
        return gate in [str(t).lower() for t in ctags]
    except Exception as e:  # noqa: BLE001
        log.error("gate_check_failed", contact_id=contact_id, error=str(e))
        return False


@router.post("/inbound", dependencies=[Depends(require_secret)])
async def inbound(request: Request) -> dict:
    payload = await request.json()
    contact_id, body, attachments, phone, tags = _extract(payload)

    if not contact_id:
        return {"status": "ignored", "reason": "no_contact_id"}

    if not await _is_agent_gated(contact_id, tags):
        return {"status": "ignored", "reason": "not_agent_gated"}

    # Áudio → transcreve antes do turno.
    if _is_audio(payload, attachments) and attachments:
        transcript = await whisper.transcribe_url(attachments[0])
        body = (body + " " + transcript).strip() if body else transcript

    if not body:
        return {"status": "ignored", "reason": "empty"}

    orchestrator.process_turn(contact_id, body, phone=phone)
    return {"status": "accepted", "contact_id": contact_id}
