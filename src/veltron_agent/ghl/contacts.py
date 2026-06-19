"""Contatos GHL — leitura, notas, tags."""
from __future__ import annotations

from typing import Any

from veltron_agent.ghl.client import GHLClient, get_client


async def get_contact(
    contact_id: str, *, client: GHLClient | None = None
) -> dict[str, Any]:
    c = client or get_client()
    data = await c.request(
        "GET",
        f"/contacts/{contact_id}",
        operation="contacts.get",
    )
    return data.get("contact", data) or {}


async def add_note(
    contact_id: str,
    body: str,
    *,
    user_id: str | None = None,
    client: GHLClient | None = None,
) -> dict[str, Any]:
    c = client or get_client()
    payload: dict[str, Any] = {"body": body}
    if user_id:
        payload["userId"] = user_id
    return await c.request(
        "POST",
        f"/contacts/{contact_id}/notes",
        operation="contacts.add_note",
        json=payload,
    )


async def add_tag(
    contact_id: str,
    tags: str | list[str],
    *,
    client: GHLClient | None = None,
) -> dict[str, Any]:
    c = client or get_client()
    tag_list = [tags] if isinstance(tags, str) else list(tags)
    return await c.request(
        "POST",
        f"/contacts/{contact_id}/tags",
        operation="contacts.add_tag",
        json={"tags": tag_list},
    )


async def remove_tag(
    contact_id: str,
    tags: str | list[str],
    *,
    client: GHLClient | None = None,
) -> dict[str, Any]:
    c = client or get_client()
    tag_list = [tags] if isinstance(tags, str) else list(tags)
    return await c.request(
        "DELETE",
        f"/contacts/{contact_id}/tags",
        operation="contacts.remove_tag",
        json={"tags": tag_list},
    )
