"""Fase 2 — CRUD de sessões + criação de schema."""
from __future__ import annotations

from sqlalchemy import delete as sa_delete
from sqlalchemy import select, text

from veltron_agent.db.engine import get_engine, get_session_factory
from veltron_agent.db.models import Base, Session

# Migração idempotente p/ tabelas agent_events já existentes em produção
# (create_all não altera colunas de tabelas pré-existentes). Só Postgres.
_AGENT_EVENTS_MIGRATIONS = (
    "ALTER TABLE agent_events ADD COLUMN IF NOT EXISTS id BIGSERIAL",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_agent_events_id ON agent_events(id)",
    "ALTER TABLE agent_events ADD COLUMN IF NOT EXISTS schema_version INT NOT NULL DEFAULT 1",
)


async def init_schema() -> None:
    """Cria todas as tabelas (idempotente). Chamado no startup."""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if engine.dialect.name == "postgresql":
            for stmt in _AGENT_EVENTS_MIGRATIONS:
                await conn.execute(text(stmt))


async def load(contact_id: str) -> Session | None:
    """Retorna a sessão persistida ou None."""
    factory = get_session_factory()
    async with factory() as db:
        return await db.get(Session, contact_id)


async def load_or_new(contact_id: str) -> Session:
    """Retorna sessão existente ou uma nova (transiente, ainda não persistida)."""
    existing = await load(contact_id)
    if existing is not None:
        return existing
    return Session(contact_id=contact_id, state={})


async def save(session: Session) -> Session:
    """Upsert da sessão. Retorna a instância persistida (recarregada)."""
    factory = get_session_factory()
    async with factory() as db:
        merged = await db.merge(session)
        await db.commit()
        await db.refresh(merged)
        return merged


async def delete(contact_id: str) -> None:
    """Remove a sessão do lead."""
    factory = get_session_factory()
    async with factory() as db:
        await db.execute(sa_delete(Session).where(Session.contact_id == contact_id))
        await db.commit()


async def list_active(limit: int = 100) -> list[Session]:
    """Sessões sem terminal_reason (em atendimento)."""
    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(
            select(Session).where(Session.terminal_reason.is_(None)).limit(limit)
        )
        return list(result.scalars().all())
