"""Camada editor — encanamento: chamada, telemetria (component), fallback."""
from __future__ import annotations

from veltron_agent import llm
from veltron_agent.config import settings
from veltron_agent.team import editor
from veltron_agent.team.schemas import BubbleSequence


async def test_editor_reescreve_e_usa_component_editor(monkeypatch):
    capturado = {}

    async def fake_parse(*, model, schema, system, user, component, temperature):
        capturado["model"] = model
        capturado["component"] = component
        capturado["schema"] = schema
        return BubbleSequence(fechamento="E aí, qual te chamou mais atenção?")

    monkeypatch.setattr(llm, "parse_structured", fake_parse)
    rascunho = BubbleSequence(abertura="Ah, pra trabalho! Pra trabalho temos...",
                              fechamento="qual modelo?")
    out = await editor.run_editor(rascunho=rascunho, last_user_text="é pra trabalho")

    assert out.fechamento == "E aí, qual te chamou mais atenção?"
    assert capturado["component"] == "editor"  # telemetria/tokens corretos
    assert capturado["model"] == settings.openai_model_editor
    assert capturado["schema"] is BubbleSequence


async def test_editor_fallback_pro_rascunho_no_erro(monkeypatch):
    async def boom(**kwargs):
        raise RuntimeError("api down")

    monkeypatch.setattr(llm, "parse_structured", boom)
    rascunho = BubbleSequence(abertura="texto original", fechamento="Pix ou cartão?")
    out = await editor.run_editor(rascunho=rascunho, last_user_text="oi")

    # Falha do editor NUNCA trava: devolve o rascunho intacto.
    assert out is rascunho
    assert out.abertura == "texto original"


async def test_editor_passa_contexto_no_payload(monkeypatch):
    visto = {}

    async def fake_parse(*, model, schema, system, user, component, temperature):
        visto["user"] = user
        return BubbleSequence(fechamento="ok?")

    monkeypatch.setattr(llm, "parse_structured", fake_parse)
    await editor.run_editor(
        rascunho=BubbleSequence(fechamento="q?"),
        last_user_text="quanto a X13?",
        historico_recente="agente: V8 R$6.590",
        modelo_em_foco={"modelo": "X13", "preco": "R$ 7.490"},
        already_greeted=True,
    )
    # Contexto chega ao editor (anti-papagaio + fronteira de fato + saudação).
    assert "X13" in visto["user"]
    assert "V8 R$6.590" in visto["user"]
    assert "already_greeted" in visto["user"]
