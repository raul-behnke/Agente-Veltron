"""Fase 2 — agent_events append-only + cálculo de custo + seed de pricing."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from veltron_agent.config import settings
from veltron_agent.db.engine import get_session_factory
from veltron_agent.db.models import AgentEvent, Pricing

# Versão da tabela de pricing (contrato §3.1/§3.2). Bump ao alterar DEFAULT_PRICING.
PRICING_VERSION = "2026-07-08"

# Preços de referência (USD). Tokens: por 1M. Whisper: por minuto de áudio.
DEFAULT_PRICING: dict[tuple[str, str], float] = {
    ("gpt-4o-mini", "input"): 0.15,
    ("gpt-4o-mini", "output"): 0.60,
    ("whisper-1", "whisper"): 0.006,
}


async def seed_pricing(overrides: dict[tuple[str, str], float] | None = None) -> None:
    """Upsert dos preços de referência (idempotente)."""
    prices = {**DEFAULT_PRICING, **(overrides or {})}
    factory = get_session_factory()
    async with factory() as db:
        for (model, kind), usd in prices.items():
            row = await db.get(Pricing, (model, kind))
            if row is None:
                db.add(Pricing(model=model, kind=kind, usd_per_unit=usd))
            else:
                row.usd_per_unit = usd
        await db.commit()


async def _price(db, model: str, kind: str) -> float:
    row = await db.get(Pricing, (model, kind))
    if row is not None:
        return row.usd_per_unit
    return DEFAULT_PRICING.get((model, kind), 0.0)


async def compute_cost(
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    whisper_seconds: float = 0.0,
) -> tuple[float, float]:
    """Retorna (custo_usd, custo_brl) para uma chamada LLM/transcrição."""
    factory = get_session_factory()
    async with factory() as db:
        in_rate = await _price(db, model, "input")
        out_rate = await _price(db, model, "output")
        whisper_rate = await _price(db, model, "whisper")

    usd = (
        (prompt_tokens / 1_000_000) * in_rate
        + (completion_tokens / 1_000_000) * out_rate
        + (whisper_seconds / 60) * whisper_rate
    )
    brl = usd * settings.usd_to_brl
    return round(usd, 8), round(brl, 8)


async def emit_event(
    event_type: str,
    *,
    contact_id: str | None = None,
    conversation_id: str | None = None,
    payload: dict | None = None,
    model: str | None = None,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    whisper_seconds: float = 0.0,
    occurred_at: datetime | None = None,
) -> AgentEvent:
    """Insere um agent_event. Calcula custo se `model` for fornecido."""
    payload = dict(payload or {})
    if model:
        cost_usd, cost_brl = await compute_cost(
            model, prompt_tokens, completion_tokens, whisper_seconds
        )
        # Contrato §3.1/§3.2 — Hub reconcilia via tokens crus (já no payload) +
        # custo/câmbio/versão calculados aqui no agente.
        payload.update(
            model=model,
            cost_usd=cost_usd,
            cost_brl=cost_brl,
            usd_brl_rate=settings.usd_to_brl,
            pricing_version=PRICING_VERSION,
        )
    else:
        cost_usd = cost_brl = 0.0

    event = AgentEvent(
        event_id=str(uuid.uuid4()),
        event_type=event_type,
        client=settings.client,
        agent=settings.agent_name,
        contact_id=contact_id,
        conversation_id=conversation_id,
        occurred_at=occurred_at or datetime.now(UTC),
        payload=payload,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        cost_usd=cost_usd,
        cost_brl=cost_brl,
    )
    factory = get_session_factory()
    async with factory() as db:
        db.add(event)
        await db.commit()
        await db.refresh(event)
        return event


async def recent_events(contact_id: str, limit: int = 50) -> list[AgentEvent]:
    """Eventos recentes de um lead (telemetria/auditoria)."""
    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(
            select(AgentEvent)
            .where(AgentEvent.contact_id == contact_id)
            .order_by(AgentEvent.occurred_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
