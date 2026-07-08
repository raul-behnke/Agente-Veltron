"""Fase 2 — modelos ORM (sessions JSONB, agent_events append-only, pricing).

`JSONB` no Postgres; degrada para `JSON` genérico em outros dialetos (sqlite nos
testes). Timestamps sempre em UTC tz-aware.
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Float,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# JSONB no Postgres, JSON genérico no resto (sqlite em teste).
JSONType = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Session(Base):
    """Estado do lead — fonte de verdade (substitui `leads`). State em JSONB."""

    __tablename__ = "sessions"

    contact_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    terminal_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class AgentEvent(Base):
    """Append-only — envelope canônico + denormalização de tokens/custo."""

    __tablename__ = "agent_events"

    # Cursor incremental p/ export do Hub (WHERE id > since ORDER BY id ASC).
    # BigInteger PK -> BIGSERIAL no Postgres, INTEGER autoincrement no sqlite.
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    event_id: Mapped[str] = mapped_column(
        String(36), nullable=False, unique=True, index=True
    )
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    client: Mapped[str] = mapped_column(String(64), nullable=False)
    agent: Mapped[str] = mapped_column(String(64), nullable=False)
    contact_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )
    payload: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)

    # Denormalização de custo (preenchido quando o evento é uma chamada LLM).
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cost_brl: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class Pricing(Base):
    """Custo por (modelo, kind). PK composta.

    `kind`: 'input' | 'output' → `usd_per_unit` = USD por 1M tokens.
            'whisper'          → `usd_per_unit` = USD por minuto de áudio.
    """

    __tablename__ = "pricing"

    model: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    usd_per_unit: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
