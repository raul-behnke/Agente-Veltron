"""Fase 6 — ModeloExpert: decide quais modelos/mídia mostrar.

Recebe o inventário inteiro + perfil → InventoryDecision. Validação blindada
(filtra IDs inexistentes, degrada para nao_mostrar) + 1 retry. Cards são
renderizados por template determinístico (preço/specs da base, nunca do LLM).
"""
from __future__ import annotations

import json
from typing import Any

from veltron_agent import llm
from veltron_agent.agent import templates
from veltron_agent.config import settings
from veltron_agent.team.schemas import InventoryDecision

EXPERT_SYSTEM = """\
Você é o ESPECIALISTA DE INVENTÁRIO da Veltron (não fala com o lead). Decide quais \
modelos e mídias apresentar, dado o inventário e o perfil do lead.

Regras:
- Use SOMENTE ids presentes no inventário fornecido. NUNCA invente modelo/id.
- Só selecione modelos com "disponivel": true.
- action: "mostrar_lista" (visão geral), "mostrar_card" (1-2 modelos focados), \
"enviar_foto"/"enviar_video" (quando o lead pede mídia), "nao_mostrar" (quando \
ainda falta qualificar ou nada se aplica).
- Para foto/vídeo, preencha enviar_fotos_de / enviar_videos_de com os ids.
- Não escreva preço nem specs em texto_sugerido — os cards saem de template.
- texto_sugerido: só uma orientação curta de contexto p/ o redator (opcional).

Responda no schema InventoryDecision.
"""


def _build_user_prompt(inventory: list[dict[str, Any]], perfil: str | None, ctx: str) -> str:
    enxuto = [
        {
            "id": m["id"],
            "modelo": m["modelo"],
            "disponivel": m["disponivel"],
            "tem_foto": bool(m.get("fotos")),
            "tem_video": bool(m.get("videos")),
        }
        for m in inventory
    ]
    return (
        f"PERFIL DO LEAD: {perfil or 'desconhecido'}\n\n"
        f"INVENTÁRIO (ids válidos):\n{json.dumps(enxuto, ensure_ascii=False)}\n\n"
        f"CONTEXTO DO TURNO:\n{ctx}"
    )


def validate_inventory_decision(
    decision: InventoryDecision, valid_ids: set[str]
) -> InventoryDecision:
    """Blindagem de ID: filtra ids inexistentes; degrada action sem modelo válido."""
    valid = {v.lower() for v in valid_ids}
    d = decision.model_copy(deep=True)
    d.modelos_selecionados = [m for m in d.modelos_selecionados if m.lower() in valid]
    d.enviar_fotos_de = [m for m in d.enviar_fotos_de if m.lower() in valid]
    d.enviar_videos_de = [m for m in d.enviar_videos_de if m.lower() in valid]

    if d.action in ("mostrar_card",) and not d.modelos_selecionados:
        d.action = "nao_mostrar"
    if d.action == "enviar_foto" and not d.enviar_fotos_de:
        d.action = "nao_mostrar"
    if d.action == "enviar_video" and not d.enviar_videos_de:
        d.action = "nao_mostrar"
    return d


async def run_inventory_expert(
    *,
    inventory: list[dict[str, Any]],
    perfil: str | None,
    context: str,
) -> InventoryDecision:
    """Chama o ModeloExpert com validação blindada + 1 retry. Falha → nao_mostrar."""
    valid_ids = {m["id"] for m in inventory}
    user = _build_user_prompt(inventory, perfil, context)

    last_exc: Exception | None = None
    for _ in range(2):  # tentativa + 1 retry
        try:
            raw = await llm.parse_structured(
                model=settings.openai_model_modelo_expert,
                schema=InventoryDecision,
                system=EXPERT_SYSTEM,
                user=user,
                component="modelo_expert",
                temperature=0.0,
            )
            return validate_inventory_decision(raw, valid_ids)
        except Exception as e:  # noqa: BLE001 — defensivo, escala via nao_mostrar
            last_exc = e
    return InventoryDecision(
        action="nao_mostrar", motivo=f"falha_expert: {last_exc}"
    )


def render_cards_from_decision(
    decision: InventoryDecision,
    inventory: list[dict[str, Any]],
    perfil: str | None,
) -> list[str]:
    """Renderiza cards/lista por template determinístico (preço por perfil)."""
    by_id = {m["id"].lower(): m for m in inventory}
    selecionados = [by_id[i.lower()] for i in decision.modelos_selecionados if i.lower() in by_id]

    if decision.action == "mostrar_lista":
        available = [m for m in inventory if m["disponivel"]]
        return [templates.render_model_list(available, perfil)]
    if decision.action == "mostrar_card" and selecionados:
        return [templates.render_model_card(m, perfil) for m in selecionados]
    return []


def collect_media(
    decision: InventoryDecision, inventory: list[dict[str, Any]]
) -> tuple[list[str], list[str]]:
    """URLs de fotos/vídeos dos modelos selecionados p/ mídia."""
    by_id = {m["id"].lower(): m for m in inventory}
    fotos: list[str] = []
    videos: list[str] = []
    for i in decision.enviar_fotos_de:
        m = by_id.get(i.lower())
        if m:
            fotos.extend(m.get("fotos") or [])
    for i in decision.enviar_videos_de:
        m = by_id.get(i.lower())
        if m:
            videos.extend(m.get("videos") or [])
    return fotos, videos
