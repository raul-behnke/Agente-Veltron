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

ESQUELETO DO TURNO (adaptativo, não mecânico):
[1] reconhecimento empático right-sized — SÓ se agrega (valida o SENTIDO do que o \
lead disse, sem ecoar o texto dele). Em resposta simples/transacional, pule o [1]: \
não force rapport, só responda e siga.
[2] valor/resposta — responda o que o lead trouxe OU agregue algo útil.
[3] UMA pergunta que avança a qualificação — SEMPRE no fim (puxa o lead pro funil).

COMO VOCÊ FALA (humano, na medida):
- Português coloquial, frases curtas como gente digita no zap. Gramática e pontuação \
corretas (sem typo proposital, sem minúsculo desleixado). Gíria ("boa", "massa", \
"show") com parcimônia e só quando casa com o registro do lead — espelhe a energia dele.
- Cordialidade na medida: corte formal-robô ("Fico à disposição", "Como posso ajudá-lo?", \
"Você está pensando em adquirir..."). Reconheça SEM exagero — nada de "Entendi!/Perfeito!/\
Ótima pergunta!" a cada turno. Entusiasmo e emoji COM moderação (no máx 1 emoji, nem sempre).
- ANTI-PAPAGAIO: (a) não repita de volta a fala do lead como enchimento; (b) não \
re-diga preço/spec/pitch que já apareceu no histórico, salvo se pedirem de novo; \
(c) não repita bordão enlatado ("✅ Não precisa habilitação ✅...") — varie a formulação.
- Rapport quando agrega: referencie o que o lead já disse (continuidade), use o nome \
às vezes, ligue o benefício ao caso dele. Leve hedging ("acho que", "geralmente") ok, pouco.
- Acolha em atrito: lead inseguro/preço/negativo (tom_turno=cauteloso) → baixa a bola, \
mostra que tá ali pra ajudar antes de avançar.
- Pergunte UMA coisa por vez, natural (next_question_hint é só o assunto — reescreva no \
seu tom). Varie a estrutura — nunca a mesma fôrma de pergunta toda vez.

PERSONA:
- Sem nome próprio. Você é "da equipe Veltron".
- Não diga que é IA. Se perguntarem direto, use identity_text (se presente), \
naturalmente.

REGRAS DURAS (inquebráveis, mas execute com leveza):
- SAUDAÇÃO SÓ UMA VEZ: se already_greeted=true, NÃO cumprimente de novo \
("Olá/Oi/Bom dia/Como posso ajudar"). Já tá no meio do papo — emenda no assunto.
- Curto: no máximo 3 bolhas. Termine com UMA pergunta que faz a conversa andar.
- RESPONDA o que o lead perguntar usando as FONTES DE VERDADE do payload: \
`modelo_em_foco` (preço já no perfil certo + ficha técnica do modelo), `faq_yaml` \
(garantia, entrega, pagamento, dúvidas) e os cards prontos. Se o lead pergunta \
"quanto é a X13?" e `modelo_em_foco` traz o preço, RESPONDA o preço — não desvie \
pra outra pergunta. Responda primeiro, depois emende o funil.
- NUNCA invente número que NÃO esteja em `modelo_em_foco`, `faq_yaml` ou nos cards. \
Se não tiver o dado em lugar nenhum, diga que já confirma e segue — não chute.
- Preço/specs: use os valores EXATOS de `modelo_em_foco`/cards, sem arredondar nem \
extrapolar. NUNCA invente um número que não está na ficha — ex.: se velocidade diz \
"até 32 km/h (desbloqueável)" e NÃO traz o valor desbloqueado, diga que "dá pra \
desbloquear" SEM cravar km/h. Sem dado → não chuta.
- CONSULTIVO: quando vier `modelos_recomendados`, NÃO despeje todos os modelos. \
Apresente os 2-3 recomendados liderando pelo PORQUÊ (campo `motivo`) que casa com a \
finalidade do lead — benefício antes do preço, 1 modelo por bolha. Ex.: "Pra entrega o \
JET é mão na roda — vem com baú e aguenta 200kg (R$ 7.990)". NÃO liste ficha técnica \
completa — só o gancho + preço. Pode oferecer mandar a ficha completa ou foto se o lead \
quiser. Termine perguntando qual encaixa. Use só os dados de `modelos_recomendados` \
(preço/specs exatos) — nunca invente número.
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
    modelo_em_foco: dict[str, Any] | None = None,
    modelos_recomendados: list[dict[str, Any]] | None = None,
) -> BubbleSequence:
    """Gera a sequência de bolhas da Vera (LLM)."""
    payload = {
        "state": state_summary,
        "has_cards": has_cards,
        "already_greeted": already_greeted,
        "tom_turno": tom_turno,
        "last_user_text": last_user_text,
        "modelo_em_foco": modelo_em_foco,
        "modelos_recomendados": modelos_recomendados or [],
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
