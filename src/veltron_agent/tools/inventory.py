"""Fase 3 — inventário de modelos (GHL Custom Value JSON, cache TTL 5min).

Preço/specs vêm SEMPRE da base; o LLM nunca inventa. `load_inventory` lê o
Custom Value de stock, normaliza cada veículo no schema scooter (PRD §10) e
cacheia por `stock_cache_ttl_seconds`.
"""
from __future__ import annotations

import json
from typing import Any

from unidecode import unidecode

from veltron_agent.cache import TTLCache
from veltron_agent.config import settings
from veltron_agent.ghl import custom_values


def _norm_key(text: str) -> str:
    """Normaliza p/ comparação: sem acento, minúsculo, sem espaços extras."""
    return unidecode(str(text or "")).strip().lower()


def _slug(text: str) -> str:
    return _norm_key(text).replace(" ", "")


def _parse_stock(raw: str) -> list[dict[str, Any]]:
    """Aceita lista crua, {"modelos":[...]} ou {"models":[...]}. Vazio → []."""
    raw = (raw or "").strip()
    if not raw:
        return []
    data = json.loads(raw)
    if isinstance(data, dict):
        data = data.get("modelos") or data.get("models") or data.get("items") or []
    if not isinstance(data, list):
        return []
    return [v for v in data if isinstance(v, dict)]


def _normalize_vehicle(v: dict[str, Any]) -> dict[str, Any]:
    """Garante o schema scooter completo, com defaults seguros."""
    modelo = str(v.get("modelo") or v.get("nome") or "").strip()
    vid = str(v.get("id") or _slug(modelo))
    status = str(v.get("status") or "ATIVO").strip().upper()
    disponivel = v.get("disponivel")
    if disponivel is None:
        disponivel = status == "ATIVO"
    return {
        "id": vid,
        "modelo": modelo,
        "status": status,
        "disponivel": bool(disponivel),
        "cores": list(v.get("cores") or []),
        "preco_varejo": v.get("preco_varejo"),
        "preco_atacado": v.get("preco_atacado"),
        "ficha_tecnica": dict(v.get("ficha_tecnica") or {}),
        "fotos": list(v.get("fotos") or []),
        "videos": list(v.get("videos") or []),
        "observacao": str(v.get("observacao") or ""),
    }


async def _fetch_inventory() -> list[dict[str, Any]]:
    raw = await custom_values.get_value(settings.ghl_stock_custom_value_id)
    return [_normalize_vehicle(v) for v in _parse_stock(raw)]


_CACHE: TTLCache[list[dict[str, Any]]] = TTLCache(
    settings.stock_cache_ttl_seconds, _fetch_inventory
)


async def load_inventory() -> list[dict[str, Any]]:
    """Lista completa de modelos normalizados (cacheada)."""
    return await _CACHE.get()


def invalidate_cache() -> None:
    _CACHE.invalidate()


async def list_available() -> list[dict[str, Any]]:
    """Modelos com `disponivel` True e status ATIVO."""
    return [
        m for m in await load_inventory() if m["disponivel"] and m["status"] == "ATIVO"
    ]


async def get_model_details(model_id_or_name: str) -> dict[str, Any] | None:
    """Busca por id ou nome (case/acento-insensível). None se não achar."""
    key = _norm_key(model_id_or_name)
    slug = _slug(model_id_or_name)
    for m in await load_inventory():
        if _norm_key(m["id"]) == key or _slug(m["modelo"]) == slug or _norm_key(m["modelo"]) == key:
            return m
    return None


def summarize(models: list[dict[str, Any]]) -> str:
    """Resumo curto p/ contexto do LLM (modelo + preço varejo). Nunca specs falsas."""
    if not models:
        return "(nenhum modelo disponível)"
    linhas = []
    for m in models:
        preco = m.get("preco_varejo")
        preco_str = f"R$ {preco:,.0f}".replace(",", ".") if preco else "consultar"
        linhas.append(f"- {m['modelo']} ({m['id']}): {preco_str}")
    return "\n".join(linhas)
