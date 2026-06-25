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
Você é o ESPECIALISTA DE INVENTÁRIO da Veltron (não fala com o lead). Decide, de forma
CONSULTIVA, quais modelos apresentar — casando a FICHA TÉCNICA com a FINALIDADE do lead.

Regras:
- Use SOMENTE ids presentes no inventário. NUNCA invente modelo/id. Só "disponivel": true.
- RECOMENDE 2-3 modelos que MELHOR servem à finalidade, NUNCA despeje todos. Para cada um
  preencha `recomendacoes:[{id, motivo}]` — motivo = porquê CURTO que casa com a intenção
  (use a ficha: carga, autonomia, velocidade, extras). Espelhe os mesmos ids em
  `modelos_selecionados`. Use action="mostrar_card".
- Casamento por finalidade:
  * trabalho/entrega → priorize carga alta, baú, autonomia, robustez (2 pessoas, ré/park).
  * uso_proprio/dia-a-dia → custo-benefício e agilidade.
  * lazer → velocidade/conforto/conectividade.
- FICHA FOCADA: se o lead pede a ficha/specs/detalhes de UM modelo específico ("manda a
  ficha da X11", "specs da X14"), use action="mostrar_card" com SÓ esse id em
  `modelos_selecionados` e DEIXE `recomendacoes` VAZIA — isso renderiza o card estruturado.
- action="mostrar_lista" SÓ para revenda ou quando o lead pede visão geral de tudo.
- "enviar_foto"/"enviar_video": quando o lead pede mídia (enviar_fotos_de/_videos_de).
- "nao_mostrar": ainda falta qualificar ou nada se aplica.
- NÃO escreva preço/specs em texto_sugerido — cards e o redator cuidam disso.

Responda no schema InventoryDecision.
"""


def _build_user_prompt(
    inventory: list[dict[str, Any]], perfil: str | None, finalidade: str | None, ctx: str
) -> str:
    enxuto = [
        {
            "id": m["id"],
            "modelo": m["modelo"],
            "disponivel": m["disponivel"],
            "ficha_tecnica": m.get("ficha_tecnica") or {},
            "tem_foto": bool(m.get("fotos")),
            "tem_video": bool(m.get("videos")),
        }
        for m in inventory
    ]
    return (
        f"PERFIL DO LEAD: {perfil or 'desconhecido'}\n"
        f"FINALIDADE DO LEAD: {finalidade or 'desconhecida'}\n\n"
        f"INVENTÁRIO (ids válidos + ficha):\n{json.dumps(enxuto, ensure_ascii=False)}\n\n"
        f"CONTEXTO DO TURNO:\n{ctx}"
    )


def validate_inventory_decision(
    decision: InventoryDecision, valid_ids: set[str]
) -> InventoryDecision:
    """Blindagem de ID: filtra ids inexistentes; degrada action sem modelo válido."""
    valid = {v.lower() for v in valid_ids}
    d = decision.model_copy(deep=True)
    d.recomendacoes = [r for r in d.recomendacoes if r.id.lower() in valid]
    d.modelos_selecionados = [m for m in d.modelos_selecionados if m.lower() in valid]
    # Sincroniza: se veio recomendações mas não selecionados, deriva os ids.
    if d.recomendacoes and not d.modelos_selecionados:
        d.modelos_selecionados = [r.id for r in d.recomendacoes]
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
    finalidade: str | None = None,
) -> InventoryDecision:
    """Chama o ModeloExpert com validação blindada + 1 retry. Falha → nao_mostrar."""
    valid_ids = {m["id"] for m in inventory}
    user = _build_user_prompt(inventory, perfil, finalidade, context)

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
