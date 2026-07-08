"""Export incremental de agent_events p/ o coletor do ZOI Performance Hub.

Contrato da frota (CONTRATO_EVENTOS_CANONICO §5):
  GET /export/events?since=<cursor>&secret=<hmac>
  -> {"events": [...envelope v1...], "next_cursor": <id|null>, "count": N}

Auth: secret = HMAC-SHA256(ZOI_EXPORT_SECRET, str(since)) hex (aceita cru p/ compat).
Sem ZOI_EXPORT_SECRET configurado -> 401 (fechado, nunca aberto).

Versão async (asyncpg) — reusa o engine do agente; não usa psycopg sync nem DSN
separado. Cursor = coluna `id` (BIGSERIAL / autoincrement).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from veltron_agent.db.engine import get_session_factory

router = APIRouter()

_TABLE = os.getenv("EXPORT_TABLE", "agent_events")
_MAX = 5000


def _auth_ok(provided: str | None, since: int) -> bool:
    expected = os.getenv("ZOI_EXPORT_SECRET", "")
    if not expected or not provided:
        return False
    h = hmac.new(expected.encode(), str(since).encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided, h) or hmac.compare_digest(provided, expected)


@router.get("/export/events")
async def export_events(request: Request, since: int = 0, limit: int = 1000):
    if not _auth_ok(request.query_params.get("secret"), since):
        return JSONResponse(status_code=401, content={"action": "unauthorized"})
    lim = max(1, min(int(limit), _MAX))
    sql = text(
        f"SELECT id, event_id, schema_version, event_type, client, agent, "
        f"contact_id, conversation_id, occurred_at, payload "
        f"FROM {_TABLE} WHERE id > :since ORDER BY id ASC LIMIT :lim"
    )
    events: list[dict] = []
    next_cursor: int | None = None
    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(sql, {"since": int(since), "lim": lim})
        for r in result.mappings():
            next_cursor = r["id"]
            payload = r["payload"]
            if isinstance(payload, str):
                payload = json.loads(payload or "{}")
            occurred = r["occurred_at"]
            events.append({
                "event_id": r["event_id"],
                "schema_version": r["schema_version"] or 1,
                "event_type": r["event_type"],
                "client": r["client"],
                "agent": r["agent"],
                "contact_id": r["contact_id"],
                "conversation_id": r["conversation_id"],
                "occurred_at": occurred.isoformat() if hasattr(occurred, "isoformat") else occurred,
                "payload": payload or {},
            })
    return {"events": events, "next_cursor": next_cursor, "count": len(events)}
