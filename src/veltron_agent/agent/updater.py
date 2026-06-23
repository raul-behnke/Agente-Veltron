"""Fase 4 — updater (LLM #1): extrai StateUpdate do turno e funde no SessionState.

Reaproveita do AMC: amarração de resposta curta à última pergunta; extração
multi-info em áudio; inferência contextual de alta confiança; "modelo nominado
vence origem do anúncio"; conservadorismo anti-invenção.
"""
from __future__ import annotations

import json

from veltron_agent import llm
from veltron_agent.agent.schemas import Collected, SessionState, StateUpdate, compute_missing
from veltron_agent.config import settings

UPDATER_SYSTEM = """\
Você é o componente de EXTRAÇÃO DE ESTADO (não responde ao lead) de um agente de \
vendas de scooters elétricas da Veltron, via WhatsApp.

Sua tarefa: ler o estado atual + o histórico recente + a MENSAGEM DO TURNO e \
devolver um StateUpdate estruturado. NÃO escreva resposta ao cliente.

Regras de extração:
- AMARRAÇÃO: respostas curtas se referem à ÚLTIMA pergunta feita. "sim", "esse", \
"o segundo", "trabalho" preenchem o campo que estava sendo perguntado.
- MULTI-INFO: uma mensagem (ex.: transcrição de áudio) pode preencher vários \
campos de uma vez. Extraia todos.
- INFERÊNCIA só de ALTA confiança. Na dúvida, deixe o campo None. NUNCA invente \
nome, cidade, modelo, CNPJ ou forma de pagamento.
- PERFIL é crítico: "para mim/uso próprio/trabalhar/passear" → consumidor_final. \
"revenda/loja/quantidade/atacado/CNPJ" → lojista.
- MODELO NOMINADO VENCE ORIGEM: se o lead cita um modelo explicitamente, use-o em \
modelo_interesse mesmo que diferente do anúncio de origem.
- modelo_interesse_confirmado=true só quando o lead confirma claramente o modelo.

Topics (marque os presentes):
- endereco_galpao: lead pede endereço/onde fica/quer ir à loja. (handoff)
- revenda_atacado: lojista quer condição de atacado. (handoff)
- fora_escopo: pede desconto, financiamento, crediário, negociação de preço.
- pedido_foto / pedido_video: pede mídia de um modelo.
- ver_outros_modelos / duvida_operacional: conforme o caso.

Sinais de handoff/terminal:
- pedido_humano explícito → intent=pedido_humano, humano_solicitado_count_delta=1.
- pergunta se é robô/IA → ai_identity_asked_count_delta=1.
- opt_out (não quero mais / pare) → intent=opt_out.

Responda APENAS no schema StateUpdate.
"""


def _build_user_prompt(
    *, state: SessionState, user_text: str, history_text: str, model_names: list[str]
) -> str:
    estado = state.model_dump()
    return (
        f"ESTADO ATUAL (JSON):\n{json.dumps(estado, ensure_ascii=False)}\n\n"
        f"FALTANDO (ordem de prioridade): {list(compute_missing(state.collected))}\n\n"
        f"MODELOS DISPONÍVEIS (nomes válidos p/ modelo_interesse): {model_names}\n\n"
        f"HISTÓRICO RECENTE:\n{history_text or '(vazio)'}\n\n"
        f"MENSAGEM DO TURNO:\n{user_text}"
    )


async def run_updater(
    *,
    state: SessionState,
    user_text: str,
    history_text: str = "",
    model_names: list[str] | None = None,
) -> StateUpdate:
    """Chama o LLM #1 e retorna o StateUpdate extraído do turno."""
    user = _build_user_prompt(
        state=state,
        user_text=user_text,
        history_text=history_text,
        model_names=model_names or [],
    )
    return await llm.parse_structured(
        model=settings.openai_model_updater,
        schema=StateUpdate,
        system=UPDATER_SYSTEM,
        user=user,
        component="updater",
        temperature=0.0,
    )


def _merge_collected(current: Collected, incoming: Collected) -> Collected:
    """Funde Collected: valores novos não-nulos vencem; confirmado é sticky True."""
    merged = current.model_copy(deep=True)
    inc = incoming.model_dump()
    for field, value in inc.items():
        if field == "modelo_interesse_confirmado":
            if value is True:
                merged.modelo_interesse_confirmado = True
            continue
        if value is not None and value != "":
            setattr(merged, field, value)
    # Modelo nominado vence: se mudou o modelo, reseta confirmação anterior.
    if incoming.modelo_interesse and incoming.modelo_interesse != current.modelo_interesse:
        merged.modelo_interesse = incoming.modelo_interesse
        merged.modelo_interesse_confirmado = incoming.modelo_interesse_confirmado
    return merged


def merge_into_state(state: SessionState, update: StateUpdate) -> SessionState:
    """Aplica o StateUpdate ao SessionState. Retorna novo estado (imutável-ish)."""
    new = state.model_copy(deep=True)
    new.collected = _merge_collected(state.collected, update.collected)
    new.stage = update.stage
    new.last_sentiment = update.sentiment
    new.humano_solicitado_count += max(0, update.humano_solicitado_count_delta)
    new.ai_identity_asked_count += max(0, update.ai_identity_asked_count_delta)
    if update.escalacao_pendente_motivo_set:
        new.escalacao_pendente_motivo = update.escalacao_pendente_motivo_set
    if update.terminal_reason:
        new.terminal_reason = update.terminal_reason
    new.updated_at = SessionState().updated_at  # timestamp atual
    return new
