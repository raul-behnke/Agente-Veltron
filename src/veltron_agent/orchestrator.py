"""Fase 7 — orquestrador: pipeline por turno (§5), preempção e envio de bolhas.

Removido do AMC no MVP: propose_slots/book_appointment e todo o ramo de
agendamento. Terminal → handoff Priscila.
"""
from __future__ import annotations

import asyncio
import random

import structlog

from veltron_agent import usage as usage_sink
from veltron_agent.agent import guards as guards_mod
from veltron_agent.agent import question_planner as qp
from veltron_agent.agent import updater as updater_mod
from veltron_agent.agent.schemas import SessionState
from veltron_agent.config import settings
from veltron_agent.db import events as events_db
from veltron_agent.db import sessions
from veltron_agent.ghl import conversations
from veltron_agent.metrics import TURNS_TOTAL
from veltron_agent.team import runner as team_runner
from veltron_agent.tools import faq as faq_tool
from veltron_agent.tools import handoff as handoff_tool
from veltron_agent.tools import inventory as inventory_tool

log = structlog.get_logger(__name__)

# Preempção: 1 task por contato. Novo webhook cancela o turno em andamento.
_TASKS: dict[str, asyncio.Task] = {}


def cancel_existing(contact_id: str) -> None:
    task = _TASKS.get(contact_id)
    if task and not task.done():
        task.cancel()


def process_turn(contact_id: str, message_text: str, *, phone: str | None = None) -> asyncio.Task:
    """Agenda o turno com preempção. Retorna a Task (await opcional)."""
    cancel_existing(contact_id)
    task = asyncio.ensure_future(_run_turn(contact_id, message_text, phone))
    _TASKS[contact_id] = task
    return task


# Saudação fixa (1ª mensagem). Curta e calorosa + pergunta de perfil.
GREETING_BUBBLES = [
    "Opa, tudo bem? Seja bem-vindo à Veltron ⚡",
    "Você tá pensando numa scooter pra você mesmo ou pra revender?",
]


def process_greet(contact_id: str, *, phone: str | None = None) -> asyncio.Task:
    """Agenda a saudação proativa (lead entrou no workflow, sem msg). Preempção idem turno."""
    cancel_existing(contact_id)
    task = asyncio.ensure_future(_run_greet(contact_id, phone))
    _TASKS[contact_id] = task
    return task


async def _run_greet(contact_id: str, phone: str | None) -> None:
    usage_sink.start_turn()
    try:
        await _run_greet_inner(contact_id, phone)
    except asyncio.CancelledError:
        log.info("greet_cancelled", contact_id=contact_id)
        raise
    except Exception as e:  # noqa: BLE001 — escala defensivo
        log.error("greet_failed", contact_id=contact_id, error=str(e))
        await _defensive_handoff(contact_id, phone)


async def _run_greet_inner(contact_id: str, phone: str | None) -> None:
    # 1) Estado. Não saúda de novo se terminal ou já saudado.
    orm = await sessions.load_or_new(contact_id)
    if orm.terminal_reason:
        log.info("greet_skip_terminal", contact_id=contact_id, reason=orm.terminal_reason)
        return
    state = _load_state(orm)
    if state.greeted:
        log.info("greet_skip_already_greeted", contact_id=contact_id)
        return

    # 2) conversation_id (sem histórico — é o 1º contato).
    state.conversation_id = (
        state.conversation_id
        or await conversations.get_latest_conversation_id(contact_id)
    )

    # 3) Saudação DETERMINÍSTICA (template fixo, sem LLM): abertura confiável e
    #    consistente, sem o editor de estilo enxugar as boas-vindas.
    await _send_bubbles(contact_id, team_runner.TurnResult(bubbles=list(GREETING_BUBBLES)))
    state.greeted = True

    # 4) Persiste + métrica.
    orm.state = state.model_dump()
    orm.terminal_reason = state.terminal_reason
    await sessions.save(orm)
    TURNS_TOTAL.labels(stage=state.stage, intent="qualificar").inc()


async def _run_turn(contact_id: str, message_text: str, phone: str | None) -> None:
    usage_sink.start_turn()
    try:
        await _run_turn_inner(contact_id, message_text, phone)
    except asyncio.CancelledError:
        log.info("turn_cancelled", contact_id=contact_id)
        raise
    except Exception as e:  # noqa: BLE001 — escala defensivo
        log.error("turn_failed", contact_id=contact_id, error=str(e))
        await _defensive_handoff(contact_id, phone)


def _load_state(orm) -> SessionState:
    if orm.state:
        return SessionState(**orm.state)
    return SessionState()


def dispatch_deterministic(state: SessionState, update) -> dict:
    """tom_turno + faq_yaml injetado quando é dúvida."""
    tom = "neutro"
    if update.sentiment in ("negativo", "irritado"):
        tom = "cauteloso"
    elif update.sentiment == "positivo":
        tom = "entusiasmado"
    return {"tom_turno": tom, "is_duvida": update.intent == "duvida"}


def auto_escalate_after_funnel(state: SessionState, update) -> str | None:
    """Decide terminal_reason por funil/escala (igual AMC auto_escalate)."""
    if update.intent == "opt_out":
        return "handoff_solicitado"
    if update.intent == "pedido_humano" and (
        state.humano_solicitado_count >= settings.human_request_threshold
    ):
        return "handoff_solicitado"
    if qp.funnel_complete(state) and (
        state.escalacao_pendente_motivo or state.collected.modelo_interesse_confirmado
    ):
        return "qualificado_handoff"
    return None


async def _run_turn_inner(contact_id: str, message_text: str, phone: str | None) -> None:
    # 1) Estado.
    orm = await sessions.load_or_new(contact_id)
    if orm.terminal_reason:
        log.info("turn_skip_terminal", contact_id=contact_id, reason=orm.terminal_reason)
        return
    state = _load_state(orm)

    # 2) Histórico GHL + conversation_id.
    conv_id = state.conversation_id or await conversations.get_latest_conversation_id(contact_id)
    history_text = ""
    if conv_id:
        state.conversation_id = conv_id
        msgs = await conversations.get_messages(conv_id)
        history_text = _format_history(msgs)

    # 3-4) Updater + merge.
    inventory = await inventory_tool.load_inventory()
    model_names = [m["modelo"] for m in inventory]
    update = await updater_mod.run_updater(
        state=state,
        user_text=message_text,
        history_text=history_text,
        model_names=model_names,
    )
    state = updater_mod.merge_into_state(state, update)

    # 6) Dispatch determinístico (faq quando dúvida ou tópico operacional).
    disp = dispatch_deterministic(state, update)
    faq_topics = {"duvida_operacional", "fora_escopo"}
    if disp["is_duvida"] or (faq_topics & set(update.topics)):
        faq_yaml = faq_tool.render_faq_yaml(await faq_tool.get_faq_entries())
    else:
        faq_yaml = ""

    # 7) Guards críticos.
    guard_outcome = guards_mod.apply_guards(
        state, update, message_text, ai_identity_threshold=settings.ai_identity_admit_at
    )

    # Persiste motivo de escalação pendente (fora-escopo/atacado) p/ auto-escalate.
    if update.escalacao_pendente_motivo_set and not state.escalacao_pendente_motivo:
        state.escalacao_pendente_motivo = update.escalacao_pendente_motivo_set

    # 8) Time → bolhas.
    result = await team_runner.run_team_turn(
        state=state,
        update=update,
        user_text=message_text,
        inventory=inventory,
        guard_outcome=guard_outcome,
        faq_yaml=faq_yaml,
        historico_recente=history_text,
    )

    # 10) Envia bolhas (mídia primeiro, depois texto com sleep humano).
    await _send_bubbles(contact_id, result)
    state.greeted = True
    if result.cards:
        state.lineup_apresentado = True
        state.models_shown = list(
            dict.fromkeys([*state.models_shown, *(d.lower() for d in (result.decision.modelos_selecionados if result.decision else []))])
        )

    # 11) Terminal → handoff.
    terminal = guard_outcome.terminal_reason or auto_escalate_after_funnel(state, update) or update.terminal_reason
    if terminal:
        state.terminal_reason = terminal
        await handoff_tool.encaminhar_para_priscila(
            contact_id,
            state,
            terminal_reason=terminal,
            handoff_reason=guard_outcome.handoff_reason or update.handoff_reason,
            phone=phone,
        )

    # 12) Persiste + métrica + telemetria de custo.
    orm.state = state.model_dump()
    orm.terminal_reason = state.terminal_reason
    await sessions.save(orm)
    TURNS_TOTAL.labels(stage=state.stage, intent=update.intent).inc()
    await _flush_usage_events(contact_id, state.conversation_id)


async def _flush_usage_events(contact_id: str, conversation_id: str | None) -> None:
    """Drena o sink de uso do turno → agent_events com custo USD/BRL."""
    if not settings.telemetry_events_enabled:
        usage_sink.drain()
        return
    for rec in usage_sink.drain():
        is_whisper = rec.component == "whisper"
        # Payload canônico (contrato §3.1/§3.2). Tokens crus p/ o Hub reconciliar;
        # emit_event injeta model/cost/usd_brl_rate/pricing_version.
        if is_whisper:
            payload = {
                "component": rec.component,
                "audio_seconds": rec.audio_seconds or 0.0,
                "latency_ms": rec.latency_ms,
            }
        else:
            payload = {
                "component": rec.component,
                "input_tokens": rec.tokens_input,
                "output_tokens": rec.tokens_output,
                "total_tokens": rec.tokens_total,
                "reasoning_tokens": rec.reasoning_tokens,
                "latency_ms": rec.latency_ms,
            }
        try:
            await events_db.emit_event(
                "WHISPER_TRANSCRIPTION" if is_whisper else "LLM_CALL",
                contact_id=contact_id,
                conversation_id=conversation_id,
                payload=payload,
                model=rec.model,
                prompt_tokens=rec.tokens_input,
                completion_tokens=rec.tokens_output,
                whisper_seconds=rec.audio_seconds or 0.0,
            )
        except Exception as e:  # noqa: BLE001
            log.error("usage_event_emit_failed", component=rec.component, error=str(e))


async def _send_bubbles(contact_id: str, result: team_runner.TurnResult) -> None:
    """Fotos/vídeos em paralelo primeiro; depois bolhas com sleep aleatório."""
    media = [*result.fotos, *result.videos]
    if media:
        await asyncio.gather(
            *(conversations.send_message(contact_id, "", attachments=[m]) for m in media),
            return_exceptions=True,
        )
    for i, bubble in enumerate(result.bubbles):
        if not bubble:
            continue
        await conversations.send_message(contact_id, bubble)
        if i < len(result.bubbles) - 1:
            await asyncio.sleep(
                random.uniform(settings.responder_sleep_min, settings.responder_sleep_max)
            )


async def _defensive_handoff(contact_id: str, phone: str | None) -> None:
    """Falha técnica → escala defensivo (handoff_erro) sem travar."""
    try:
        orm = await sessions.load_or_new(contact_id)
        state = _load_state(orm)
        state.terminal_reason = "handoff_erro"
        await handoff_tool.encaminhar_para_priscila(
            contact_id, state, terminal_reason="handoff_erro",
            handoff_reason="falha técnica no atendimento", phone=phone,
        )
        orm.state = state.model_dump()
        orm.terminal_reason = "handoff_erro"
        await sessions.save(orm)
    except Exception as e:  # noqa: BLE001
        log.error("defensive_handoff_failed", contact_id=contact_id, error=str(e))


def _format_history(msgs: list[dict]) -> str:
    linhas = []
    for m in msgs[-20:]:
        who = "lead" if m.get("direction") == "inbound" else "agente"
        body = (m.get("body") or "").strip()
        if body:
            linhas.append(f"{who}: {body}")
    return "\n".join(linhas)
