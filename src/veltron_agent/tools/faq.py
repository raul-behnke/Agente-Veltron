"""Fase 3 — FAQ/objeções (GHL Custom Value, cache TTL). Base de conhecimento Vera.

O Custom Value FAQ guarda o JSON do questionário respondido pelos donos
(100 perguntas). `get_faq_entries` devolve [{section, question, answer}].
`get_faq_raw` devolve a string crua p/ injeção direta no prompt.
"""
from __future__ import annotations

import json
from typing import Any

from veltron_agent.cache import TTLCache
from veltron_agent.config import settings
from veltron_agent.ghl import custom_values


async def _fetch_faq() -> str:
    return await custom_values.get_value(settings.ghl_faq_custom_value_id)


_CACHE: TTLCache[str] = TTLCache(settings.faq_cache_ttl_seconds, _fetch_faq)


def invalidate_cache() -> None:
    _CACHE.invalidate()


async def get_faq_raw() -> str:
    """String crua do Custom Value FAQ (cacheada)."""
    return await _CACHE.get()


def parse_faq(raw: str) -> list[dict[str, Any]]:
    """Extrai entradas respondidas do JSON do questionário. Tolerante a formato."""
    raw = (raw or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return []
    answers = data.get("answers") if isinstance(data, dict) else data
    if not isinstance(answers, list):
        return []
    out = []
    for a in answers:
        if not isinstance(a, dict):
            continue
        ans = (a.get("answer") or "").strip()
        if not ans:
            continue
        out.append(
            {
                "section": a.get("section") or "",
                "question": (a.get("question") or "").strip(),
                "answer": ans,
            }
        )
    return out


async def get_faq_entries() -> list[dict[str, Any]]:
    """Lista de entradas FAQ respondidas (section/question/answer)."""
    return parse_faq(await get_faq_raw())


def render_faq_yaml(entries: list[dict[str, Any]]) -> str:
    """Texto compacto agrupado por seção p/ contexto da Vera (`faq_yaml`)."""
    if not entries:
        return ""
    by_section: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        by_section.setdefault(e["section"], []).append(e)
    blocks = []
    for section, items in by_section.items():
        linhas = [f"## {section}"] if section else []
        for it in items:
            linhas.append(f"- P: {it['question']}\n  R: {it['answer']}")
        blocks.append("\n".join(linhas))
    return "\n\n".join(blocks)
