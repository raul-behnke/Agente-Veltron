"""Fase 0 — smoke: app importa, config carrega, /health responde."""
from fastapi.testclient import TestClient

from veltron_agent.config import settings
from veltron_agent.main import app


def test_config_defaults():
    assert settings.openai_model_updater == "gpt-4o-mini"
    assert settings.openai_model_vera == "gpt-4o-mini"
    assert settings.openai_model_modelo_expert == "gpt-4o-mini"
    assert settings.ghl_tag_agent_gate == "agente-ia"
    assert settings.client == "veltron"


def test_health_endpoint():
    # Sem Postgres no CI de unidade, db fica degraded — endpoint deve responder 200.
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] in {"ok", "degraded"}
        assert "db" in body


def test_metrics_endpoint():
    with TestClient(app) as client:
        resp = client.get("/metrics")
        assert resp.status_code == 200
        assert b"veltron_turns_total" in resp.content
