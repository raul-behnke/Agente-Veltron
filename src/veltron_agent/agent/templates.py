"""Fase 3 — render de cards/listas de modelo. Preço e specs SEMPRE da base.

Preço por perfil (PRD §7.2): consumidor/None → varejo; lojista → atacado.
Se o preço do perfil não existir, cai p/ varejo; se nenhum, "consultar".
"""
from __future__ import annotations

from typing import Any

# Rótulos da ficha técnica na ordem de exibição.
_FICHA_LABELS = [
    ("potencia", "Motor"),
    ("bateria", "Bateria"),
    ("autonomia", "Autonomia"),
    ("velocidade", "Velocidade"),
    ("carga_util", "Carga útil"),
]


def price_for_profile(model: dict[str, Any], perfil: str | None) -> int | None:
    """Preço conforme perfil. lojista→atacado; sem atacado → None (consultar,
    nunca mostra varejo disfarçado de atacado). Consumidor/None → varejo."""
    if perfil and perfil.lower() == "lojista":
        return model.get("preco_atacado")  # None → "consultar" → handoff comercial
    return model.get("preco_varejo")


def _fmt_price(value: int | None) -> str:
    if value is None:
        return "consultar"
    return f"R$ {value:,.0f}".replace(",", ".")


def render_model_card(model: dict[str, Any], perfil: str | None = None) -> str:
    """Card de um modelo: nome, preço (por perfil), cores, ficha técnica."""
    linhas = [f"*{model['modelo']}*", f"Valor: {_fmt_price(price_for_profile(model, perfil))}"]

    cores = model.get("cores") or []
    if cores:
        linhas.append(f"Cores: {', '.join(cores)}")

    ficha = model.get("ficha_tecnica") or {}
    for key, label in _FICHA_LABELS:
        val = ficha.get(key)
        if val:
            linhas.append(f"{label}: {val}")

    obs = model.get("observacao")
    if obs:
        linhas.append(obs)
    return "\n".join(linhas)


def render_model_list(models: list[dict[str, Any]], perfil: str | None = None) -> str:
    """Lista enxuta (nome + preço por perfil) p/ apresentação inicial."""
    if not models:
        return "No momento não tenho modelos disponíveis."
    linhas = []
    for m in models:
        linhas.append(f"• {m['modelo']} — {_fmt_price(price_for_profile(m, perfil))}")
    return "\n".join(linhas)
