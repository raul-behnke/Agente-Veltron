"""Fase 3 — inventário + templates. Mocka o Custom Value de stock."""
from __future__ import annotations

import json
import pathlib

import pytest

from veltron_agent.agent import templates
from veltron_agent.ghl import custom_values
from veltron_agent.tools import inventory

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "stock_mini.json"
STOCK_RAW = FIXTURE.read_text()


@pytest.fixture(autouse=True)
def _mock_stock(monkeypatch):
    async def fake_get_value(custom_value_id, *, client=None):
        return STOCK_RAW

    monkeypatch.setattr(custom_values, "get_value", fake_get_value)
    inventory.invalidate_cache()
    yield
    inventory.invalidate_cache()


async def test_load_and_normalize():
    models = await inventory.load_inventory()
    assert len(models) == 3
    x11 = next(m for m in models if m["id"] == "x11")
    assert x11["modelo"] == "X11"
    assert x11["disponivel"] is True
    assert x11["preco_varejo"] == 6990
    assert x11["ficha_tecnica"]["potencia"] == "1000W"
    assert "fotos" in x11 and "videos" in x11


async def test_list_available_filters_inactive():
    avail = await inventory.list_available()
    ids = {m["id"] for m in avail}
    assert ids == {"x11", "x14"}  # g22 INATIVO/indisponível fora


async def test_get_model_details_by_id_name_accent():
    assert (await inventory.get_model_details("x11"))["modelo"] == "X11"
    assert (await inventory.get_model_details("X11"))["id"] == "x11"
    assert (await inventory.get_model_details("x 14")) is not None
    assert await inventory.get_model_details("inexistente") is None


async def test_summarize():
    s = inventory.summarize(await inventory.list_available())
    assert "X11" in s
    assert "R$ 6.990" in s


async def test_cache_hit(monkeypatch):
    calls = {"n": 0}

    async def counting(cid, *, client=None):
        calls["n"] += 1
        return STOCK_RAW

    monkeypatch.setattr(custom_values, "get_value", counting)
    inventory.invalidate_cache()
    await inventory.load_inventory()
    await inventory.load_inventory()
    assert calls["n"] == 1  # segunda chamada vem do cache


def test_parse_stock_variants():
    assert inventory._parse_stock("") == []
    assert inventory._parse_stock("[]") == []
    assert len(inventory._parse_stock(json.dumps([{"modelo": "A"}]))) == 1
    assert len(inventory._parse_stock(json.dumps({"models": [{"modelo": "B"}]}))) == 1


def test_normalize_defaults():
    v = inventory._normalize_vehicle({"modelo": "Test Model"})
    assert v["id"] == "testmodel"
    assert v["status"] == "ATIVO"
    assert v["disponivel"] is True
    assert v["cores"] == []


# --- templates ---

async def test_render_card_price_by_profile():
    x11 = await inventory.get_model_details("x11")
    card_consumidor = templates.render_model_card(x11, "consumidor")
    card_lojista = templates.render_model_card(x11, "lojista")
    assert "R$ 6.990" in card_consumidor  # varejo
    assert "R$ 6.300" in card_lojista  # atacado
    assert "Motor: 1000W" in card_consumidor


async def test_render_card_lojista_sem_atacado_mostra_consultar():
    # g22 não tem preco_atacado → "consultar" (nunca varejo disfarçado de atacado)
    g22 = await inventory.get_model_details("g22")
    card = templates.render_model_card(g22, "lojista")
    assert "consultar" in card
    assert "R$ 8.990" not in card  # não vaza varejo como atacado


async def test_render_card_lojista_com_atacado():
    x11 = await inventory.get_model_details("x11")
    card = templates.render_model_card(x11, "lojista")
    assert "R$ 6.300" in card  # atacado real da base


async def test_render_model_list():
    out = templates.render_model_list(await inventory.list_available())
    assert "X11" in out and "X14" in out
    assert "R$ 6.990" in out


def test_render_list_empty():
    assert "não tenho modelos" in templates.render_model_list([])
