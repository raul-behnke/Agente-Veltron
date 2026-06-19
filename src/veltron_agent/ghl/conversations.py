"""Conversas/mensagens GHL. Canal SMS, mídia via `attachments`."""
from __future__ import annotations

from typing import Any

from veltron_agent.config import settings
from veltron_agent.ghl.client import GHLClient, get_client


async def search_conversations(
    contact_id: str,
    *,
    client: GHLClient | None = None,
    limit: int = 1,
) -> list[dict[str, Any]]:
    """Conversas de um contato (mais recentes primeiro)."""
    c = client or get_client()
    data = await c.request(
        "GET",
        "/conversations/search",
        operation="conversations.search",
        params={
            "locationId": c.location_id,
            "contactId": contact_id,
            "limit": limit,
        },
    )
    return data.get("conversations", []) or []


async def get_latest_conversation_id(
    contact_id: str, *, client: GHLClient | None = None
) -> str | None:
    convs = await search_conversations(contact_id, client=client, limit=1)
    if not convs:
        return None
    return convs[0].get("id")


async def get_messages(
    conversation_id: str,
    *,
    client: GHLClient | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Mensagens de uma conversa (ordem da API). `limit` default = histórico configurado."""
    c = client or get_client()
    data = await c.request(
        "GET",
        f"/conversations/{conversation_id}/messages",
        operation="conversations.messages",
        params={"limit": limit or settings.conversation_history_limit},
    )
    msgs = data.get("messages", data)
    if isinstance(msgs, dict):
        msgs = msgs.get("messages", [])
    return msgs or []


async def send_message(
    contact_id: str,
    message: str,
    *,
    attachments: list[str] | None = None,
    client: GHLClient | None = None,
) -> dict[str, Any]:
    """Envia mensagem SMS ao lead. Mídia (foto/vídeo) via `attachments` (URLs)."""
    c = client or get_client()
    body: dict[str, Any] = {
        "type": "SMS",
        "contactId": contact_id,
        "message": message,
    }
    if attachments:
        body["attachments"] = attachments
    return await c.request(
        "POST",
        "/conversations/messages",
        operation="conversations.send",
        json=body,
    )
