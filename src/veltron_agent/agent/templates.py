"""Fase 3 — render de cards/listas de modelo. Preço e specs SEMPRE da base.

Preço por perfil (PRD §7.2): consumidor/None → varejo; lojista → atacado.
Se o preço do perfil não existir, cai p/ varejo; se nenhum, "consultar".
"""
from __future__ import annotations

from typing import Any

# Rótulos da ficha técnica na ordem de exibição (emoji + label).
_FICHA_LABELS = [
    ("potencia", "⚙️", "Motor"),
    ("bateria", "🔋", "Bateria"),
    ("autonomia", "🛣️", "Autonomia"),
    ("velocidade", "⚡", "Velocidade"),
    ("carga_util", "📦", "Carga útil"),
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
    """Card estruturado de um modelo: cabeçalho, preço/cores, ficha técnica.

    Layout WhatsApp: blocos separados por linha em branco, emoji por campo e
    quebras de linha pra leitura fácil no chat.
    """
    blocos: list[str] = []

    # Cabeçalho.
    blocos.append(f"🛵 *{model['modelo']}*")

    # Bloco preço + cores.
    cabecalho = [f"💰 *Valor:* {_fmt_price(price_for_profile(model, perfil))}"]
    cores = model.get("cores") or []
    if cores:
        cabecalho.append(f"🎨 *Cores:* {', '.join(cores)}")
    blocos.append("\n".join(cabecalho))

    # Bloco ficha técnica.
    ficha = model.get("ficha_tecnica") or {}
    specs = [
        f"{emoji} {label}: {ficha[key]}"
        for key, emoji, label in _FICHA_LABELS
        if ficha.get(key)
    ]
    if specs:
        blocos.append("📋 *Ficha técnica*\n" + "\n".join(specs))

    obs = model.get("observacao")
    if obs:
        blocos.append(f"ℹ️ {obs}")

    return "\n\n".join(blocos)


def render_model_list(models: list[dict[str, Any]], perfil: str | None = None) -> str:
    """Lista enxuta (nome + preço por perfil) p/ apresentação inicial."""
    if not models:
        return "No momento não tenho modelos disponíveis."
    linhas = []
    for m in models:
        linhas.append(f"• {m['modelo']} — {_fmt_price(price_for_profile(m, perfil))}")
    return "\n".join(linhas)
