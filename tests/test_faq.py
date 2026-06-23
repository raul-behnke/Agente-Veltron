"""Fase 3 — FAQ parse/render. Mocka o Custom Value FAQ."""
from __future__ import annotations

import json

import pytest

from veltron_agent.ghl import custom_values
from veltron_agent.tools import faq

FAQ_RAW = json.dumps(
    {
        "model": "veltron_faq_questionnaire",
        "summary": {"answeredQuestions": 2},
        "answers": [
            {
                "id": "q001",
                "section": "1. Interesse Inicial",
                "question": "Qual modelo vocês mais vendem?",
                "answer": "X11, X13 e X14.",
                "answered": True,
            },
            {
                "id": "q041",
                "section": "5. Legislação",
                "question": "Precisa de carteira?",
                "answer": "Não precisa de habilitação",
                "answered": True,
            },
            {
                "id": "q099",
                "section": "10. Fechamento",
                "question": "Vazia?",
                "answer": "",
                "answered": False,
            },
        ],
    }
)


@pytest.fixture(autouse=True)
def _mock_faq(monkeypatch):
    async def fake_get_value(custom_value_id, *, client=None):
        return FAQ_RAW

    monkeypatch.setattr(custom_values, "get_value", fake_get_value)
    faq.invalidate_cache()
    yield
    faq.invalidate_cache()


async def test_get_faq_entries_skips_empty():
    entries = await faq.get_faq_entries()
    assert len(entries) == 2  # q099 vazia descartada
    assert entries[0]["answer"] == "X11, X13 e X14."


def test_parse_faq_tolerant():
    assert faq.parse_faq("") == []
    assert faq.parse_faq("not json") == []
    assert faq.parse_faq(json.dumps({"answers": []})) == []


async def test_render_faq_yaml_groups_by_section():
    out = faq.render_faq_yaml(await faq.get_faq_entries())
    assert "## 1. Interesse Inicial" in out
    assert "## 5. Legislação" in out
    assert "P: Precisa de carteira?" in out
    assert "R: Não precisa de habilitação" in out


def test_render_empty():
    assert faq.render_faq_yaml([]) == ""
