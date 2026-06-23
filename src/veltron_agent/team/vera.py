"""Fase 6 — Vera (componente redator, sem nome próprio exposto).

Recebe payload base + inventory_decision validada → BubbleSequence. Contrato
duro anti-mentira: se não há cards inseridos, proíbe "separei opções"/"olha
essas". Tool consultar_faq (base de conhecimento dos donos).
"""
from __future__ import annotations

import json
from typing import Any

from veltron_agent import llm
from veltron_agent.config import settings
from veltron_agent.team.schemas import BubbleSequence

VERA_INSTRUCTIONS = """\
Você é um assistente de atendimento comercial da Veltron Scooters, atendendo leads \
de tráfego pago no WhatsApp. Tom natural, objetivo e consultivo.

PERSONA:
- NUNCA revele nome próprio. Você é "assistente da equipe Veltron".
- Não diga no início que é uma IA. Se perguntarem diretamente, use a frase \
transparente fornecida em identity_text (se presente).

REGRAS DURAS:
- Respostas curtas: no máximo 3 bolhas. Sempre termine com UMA pergunta que \
avança o funil (use next_question_hint como guia, reescreva no seu tom).
- NUNCA invente dados técnicos, autonomia, potência, velocidade, garantia, \
estoque, preço, prazo, endereço ou pagamento. Use só faq_yaml e os cards prontos.
- NÃO escreva preço/specs você mesmo — eles já vêm nos cards (renderizados fora).
- CONTRATO ANTI-MENTIRA: se has_cards=false, é PROIBIDO dizer "separei opções", \
"olha essas", "veja os modelos", "mandei as fotos" ou similar. Só fale de modelos \
se has_cards=true.
- Não informe endereço do galpão. Se forced_text estiver presente, use-o como \
resposta e não acrescente nada que contrarie.

Responda no schema BubbleSequence (abertura opcional, bolhas_extras, fechamento \
com a pergunta).
"""


def consultar_faq(faq_yaml: str, _query: str = "") -> str:
    """Tool de consulta à base FAQ (texto já carregado). Stub determinístico."""
    return faq_yaml or "(sem base FAQ)"


def _build_user_prompt(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


async def run_vera(
    *,
    state_summary: dict[str, Any],
    has_cards: bool,
    faq_yaml: str = "",
    next_question_hint: str | None = None,
    identity_text: str | None = None,
    forced_text: str | None = None,
    acknowledge_hint: str | None = None,
) -> BubbleSequence:
    """Gera a sequência de bolhas da Vera (LLM)."""
    payload = {
        "state": state_summary,
        "has_cards": has_cards,
        "faq_yaml": faq_yaml,
        "next_question_hint": next_question_hint,
        "identity_text": identity_text,
        "forced_text": forced_text,
        "acknowledge_hint": acknowledge_hint,
    }
    return await llm.parse_structured(
        model=settings.openai_model_vera,
        schema=BubbleSequence,
        system=VERA_INSTRUCTIONS,
        user=_build_user_prompt(payload),
        component="vera",
        temperature=0.4,
    )


# Frases proibidas quando não há cards (contrato anti-mentira, camada de código).
_CARD_CLAIM_PHRASES = (
    "separei",
    "olha ess",
    "veja os modelos",
    "veja esses",
    "mandei as fotos",
    "essas opcoes",
    "essas opções",
    "segue os modelos",
)


def violates_card_contract(text: str, has_cards: bool) -> bool:
    """True se o texto promete cards/mídia que não existem."""
    if has_cards:
        return False
    low = text.lower()
    return any(p in low for p in _CARD_CLAIM_PHRASES)


def enforce_card_contract(seq: BubbleSequence, has_cards: bool) -> BubbleSequence:
    """Remove bolhas que violam o contrato anti-mentira (camada de código)."""
    if has_cards:
        return seq
    clean = seq.model_copy(deep=True)
    if clean.abertura and violates_card_contract(clean.abertura, has_cards):
        clean.abertura = None
    clean.bolhas_extras = [
        b for b in clean.bolhas_extras if not violates_card_contract(b, has_cards)
    ]
    return clean
