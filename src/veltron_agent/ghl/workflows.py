"""Workflows GHL — usado no handoff (nurture / encaminhar p/ humano)."""
from __future__ import annotations

from typing import Any

from veltron_agent.config import settings
from veltron_agent.ghl.client import GHLClient, get_client


async def add_to_workflow(
    contact_id: str,
    workflow_id: str | None = None,
    *,
    client: GHLClient | None = None,
) -> dict[str, Any]:
    c = client or get_client()
    wf = workflow_id or settings.ghl_handoff_workflow_id
    return await c.request(
        "POST",
        f"/contacts/{contact_id}/workflow/{wf}",
        operation="workflows.add",
    )
