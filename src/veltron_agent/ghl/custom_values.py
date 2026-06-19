"""Custom Values GHL — fonte de inventário (stock) e FAQ/objeções."""
from __future__ import annotations

from typing import Any

from veltron_agent.ghl.client import GHLClient, get_client


async def get_custom_value(
    custom_value_id: str, *, client: GHLClient | None = None
) -> dict[str, Any]:
    """Objeto customValue cru. Endpoint: /locations/{loc}/customValues/{id}."""
    c = client or get_client()
    data = await c.request(
        "GET",
        f"/locations/{c.location_id}/customValues/{custom_value_id}",
        operation="custom_values.get",
    )
    return data.get("customValue", data) or {}


def extract_value(custom_value: dict[str, Any]) -> str:
    """String `value` do objeto customValue (vazio se ausente)."""
    return (custom_value or {}).get("value", "") or ""


async def get_value(
    custom_value_id: str, *, client: GHLClient | None = None
) -> str:
    """Atalho: busca + extrai a string `value`."""
    cv = await get_custom_value(custom_value_id, client=client)
    return extract_value(cv)
