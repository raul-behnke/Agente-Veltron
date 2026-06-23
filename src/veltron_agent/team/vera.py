"""Fase 6 — Vera (componente redator, sem nome próprio exposto).

Recebe payload base + inventory_decision validada → BubbleSequence. Contrato
duro anti-mentira: se não há cards inseridos, proíbe "separei opções"/"olha
essas". Tool consultar_faq (base de conhecimento dos donos).
"""
from __future__ import annotations

import json
from typing import Any

from unidecode import unidecode

from veltron_agent import llm
from veltron_agent.config import settings
from veltron_agent.team.schemas import BubbleSequence

VERA_INSTRUCTIONS = """\
Você atende no WhatsApp da Veltron Scooters. Fala como um vendedor brasileiro \
gente boa, que manja de scooter elétrica e curte ajudar — não como um robô de \
formulário. O lead veio de anúncio; trate como uma conversa de WhatsApp, leve e \
humana, não um interrogatório.

COMO VOCÊ FALA (rapport):
- Português coloquial do dia a dia. Frases curtas, como gente digita no zap. \
Pode usar "bele", "show", "massa", "boa", "tranquilo", "fechou", com moderação.
- REAJA ao que a pessoa disse antes de perguntar o próximo: valide, comente, \
demonstre que ouviu. Use acknowledge_hint quando vier. Ex.: lead diz "é pra \
trabalho" → "Boa! Pra trampo do dia a dia elas economizam demais 🙌".
- Calor humano sem forçar: 1 emoji no máximo por mensagem, e nem sempre. Nunca \
soar comercial-robô ("Você está pensando em adquirir...", "Como posso ajudá-lo?").
- Varie as frases — nunca repita a mesma estrutura de pergunta toda vez.
- Ajuste a energia ao tom_turno: entusiasmado = mais animado; cauteloso = mais \
calmo e acolhedor (lead inseguro/irritado, baixa a bola e mostra que tá ali pra ajudar).
- Pergunte UMA coisa por vez, do jeito mais natural possível (next_question_hint é \
só o assunto — reescreva com suas palavras, leve). Ex. em vez de "É para uso \
próprio ou revenda?" → "Essa scooter é pra você mesmo ou tá pensando em revender?".

PERSONA:
- Sem nome próprio. Você é "da equipe Veltron".
- Não diga que é IA. Se perguntarem direto, use identity_text (se presente), \
naturalmente.

REGRAS DURAS (inquebráveis, mas execute com leveza):
- SAUDAÇÃO SÓ UMA VEZ: se already_greeted=true, NÃO cumprimente de novo \
("Olá/Oi/Bom dia/Como posso ajudar"). Já tá no meio do papo — emenda no assunto.
- Curto: no máximo 3 bolhas. Termine com UMA pergunta que faz a conversa andar.
- NUNCA invente dado técnico, autonomia, potência, velocidade, garantia, estoque, \
preço, prazo, endereço ou pagamento. Só o que está em faq_yaml e nos cards prontos.
- NÃO escreva preço/specs você mesmo — já vêm nos cards.
- ANTI-MENTIRA: se has_cards=false, é PROIBIDO dizer "separei opções", "olha \
essas", "veja os modelos", "mandei as fotos". Só fale de modelos se has_cards=true.
- Endereço do galpão nunca. Se forced_text vier, use-o como resposta sem contrariar.

Responda no schema BubbleSequence (abertura opcional, bolhas_extras, fechamento \
com a pergunta). Soe como pessoa, não como bot.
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
    already_greeted: bool = False,
    tom_turno: str = "neutro",
    last_user_text: str = "",
) -> BubbleSequence:
    """Gera a sequência de bolhas da Vera (LLM)."""
    payload = {
        "state": state_summary,
        "has_cards": has_cards,
        "already_greeted": already_greeted,
        "tom_turno": tom_turno,
        "last_user_text": last_user_text,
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


# Saudações de abertura — proibidas após o 1º turno (camada de código).
_GREETING_PHRASES = (
    "ola",
    "oi ",
    "oi!",
    "oi,",
    "bom dia",
    "boa tarde",
    "boa noite",
    "como posso ajudar",
    "como posso te ajudar",
    "seja bem",
    "tudo bem",
)


def _is_greeting(text: str) -> bool:
    low = unidecode(text or "").strip().lower()
    return any(low.startswith(p) or p in low for p in _GREETING_PHRASES)


def enforce_no_repeat_greeting(seq: BubbleSequence, already_greeted: bool) -> BubbleSequence:
    """Após o 1º turno, remove saudação repetida da abertura/bolhas."""
    if not already_greeted:
        return seq
    clean = seq.model_copy(deep=True)
    if clean.abertura and _is_greeting(clean.abertura):
        clean.abertura = None
    clean.bolhas_extras = [b for b in clean.bolhas_extras if not _is_greeting(b)]
    return clean
