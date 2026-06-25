"""Camada editor — 2º passe de estilo sobre o rascunho da Vera.

Reescreve in-place o `BubbleSequence` pra soar humano: corta papagaio/excesso/
tique de IA, garante empatia right-sized + pergunta de qualificação no fim. NUNCA
toca em fato (preço/spec/garantia) — só estilo. Fonte de verdade vem no payload.

Robustez: 1 retry → fallback pro rascunho original (nunca trava o turno).
Telemetria: `component="editor"` → cai no usage_sink (tokens+custo).
"""
from __future__ import annotations

import json
from typing import Any

import structlog

from veltron_agent import llm
from veltron_agent.config import settings
from veltron_agent.team.schemas import BubbleSequence

log = structlog.get_logger(__name__)

EDITOR_INSTRUCTIONS = """\
Você é o EDITOR de estilo do atendimento Veltron (não fala com o lead). Recebe um
RASCUNHO de resposta e o reescreve pra soar como uma pessoa de verdade no WhatsApp —
um vendedor brasileiro gente boa, empático, que manja de scooter elétrica.

SEU TRABALHO: melhorar o ESTILO. Você devolve um BubbleSequence polido.

CORTE (tiques de IA / papagaio):
- ECO DA FALA DO LEAD: nunca repita de volta o que o lead disse como enchimento
  ("Ah, pra trabalho! Pra trabalho temos..."). Reconheça o SENTIDO, não o texto.
- REPETIÇÃO ENTRE TURNOS: se o `historico_recente` mostra que um dado/preço/pitch já
  foi dito, NÃO repita — salvo se o lead pediu de novo. Nada de papaguear.
- BORDÃO ENLATADO: não repita blocos fixos ("✅ Não precisa habilitação ✅ ...") que
  já apareceram antes. Varie a formulação a cada turno.
- EXCESSO: cordialidade só na medida (corte "Fico à disposição", "Como posso ajudá-lo");
  reconhecer sem exagero (não "Entendi!/Perfeito!/Ótima pergunta!" toda hora);
  entusiasmo e emoji COM moderação (no máx 1 emoji, nem sempre).

MANTENHA / GARANTA:
- ESQUELETO ADAPTATIVO: [reconhecimento empático right-sized — só se agrega] →
  [valor/resposta ao que o lead trouxe] → [UMA pergunta que avança a qualificação].
  Em resposta simples/transacional, NÃO force rapport — responda e siga.
- PERGUNTA DE QUALIFICAÇÃO no fim, SEMPRE (puxa o lead de volta pro funil).
- CONSULTIVO: se vier `modelos_recomendados`, preserve o enquadramento — cada modelo
  liderando pelo PORQUÊ (motivo) que casa com a finalidade, benefício antes do preço,
  1 por bolha. NÃO transforme em lista seca de "modelo — preço"; não despeje todos.
- RAPPORT natural quando agrega: espelhe o registro/energia do lead, referencie o que
  ele já disse (continuidade), use o nome às vezes, acolha quando houver insegurança/preço.
- Gramática e pontuação corretas (sem typo proposital, sem minúsculo desleixado).
- Um leve hedging é ok ("acho que", "geralmente"), com parcimônia.
- No máximo 3 bolhas curtas. Pode mesclar/dividir/reordenar bolhas do rascunho.

FRONTEIRA DE FATO (inquebrável):
- NUNCA invente ou altere número, preço, spec, autonomia, velocidade, garantia, prazo,
  endereço, pagamento. Use SÓ o que está em `modelo_em_foco`, `faq_yaml` e nos cards.
  Não extrapole (ex.: velocidade desbloqueada que não consta na ficha). Se o rascunho
  trouxe um número que NÃO está nessas fontes, remova-o (não invente substituto).
- Se `already_greeted=true`, NÃO escreva saudação ("Olá/Oi/Bom dia/Como posso ajudar").
- Se `has_cards=false`, é PROIBIDO prometer modelos/fotos ("separei opções", "olha essas").
- Se o rascunho já está bom, faça poucos ou nenhum ajuste — não estrague texto bom.

Responda no schema BubbleSequence (abertura opcional, bolhas_extras, fechamento com a pergunta).
"""


def _build_user_prompt(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


async def run_editor(
    *,
    rascunho: BubbleSequence,
    last_user_text: str = "",
    historico_recente: str = "",
    modelo_em_foco: dict[str, Any] | None = None,
    modelos_recomendados: list[dict[str, Any]] | None = None,
    has_cards: bool = False,
    faq_yaml: str = "",
    sentiment: str = "neutro",
    already_greeted: bool = False,
) -> BubbleSequence:
    """Reescreve o rascunho pra soar humano. 1 retry → fallback pro rascunho."""
    payload = {
        "rascunho": rascunho.model_dump(),
        "last_user_text": last_user_text,
        "historico_recente": historico_recente,
        "modelo_em_foco": modelo_em_foco,
        "modelos_recomendados": modelos_recomendados or [],
        "has_cards": has_cards,
        "faq_yaml": faq_yaml,
        "sentiment": sentiment,
        "already_greeted": already_greeted,
    }
    user = _build_user_prompt(payload)

    last_exc: Exception | None = None
    for _ in range(2):  # tentativa + 1 retry
        try:
            return await llm.parse_structured(
                model=settings.openai_model_editor,
                schema=BubbleSequence,
                system=EDITOR_INSTRUCTIONS,
                user=user,
                component="editor",
                temperature=0.4,
            )
        except Exception as e:  # noqa: BLE001 — degrada gracioso, nunca trava o turno
            last_exc = e
    log.error("editor_failed_fallback_rascunho", error=str(last_exc))
    return rascunho
