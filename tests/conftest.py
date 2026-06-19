"""Env mínimo p/ importar config sem .env real (Fase 0)."""
import os

_DEFAULTS = {
    "OPENAI_API_KEY": "sk-test",
    "GHL_PIT_TOKEN": "test-token",
    "GHL_LOCATION_ID": "test-loc",
    "GHL_STOCK_CUSTOM_VALUE_ID": "test-stock",
    "GHL_FAQ_CUSTOM_VALUE_ID": "test-faq",
    "GHL_HANDOFF_WORKFLOW_ID": "test-wf",
    "WEBHOOK_SECRET": "test-secret",
}
for k, v in _DEFAULTS.items():
    os.environ.setdefault(k, v)
