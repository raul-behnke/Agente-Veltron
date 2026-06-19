# Plano de Implementação — Agente Veltron (blueprint AMC)

Base: `PRD Técnico — Veltron (adequado ao blueprint AMC).md`.
Estratégia: portar `zoi_agent` (AMC) → `veltron_agent`, adaptando domínio e
removendo agendamento. Cada fase entrega algo testável. Deps explícitas.

Stack: Python 3.11+, FastAPI, AGNO, SQLAlchemy async + Postgres, OpenAI
(gpt-4o-mini), GHL API, Docker.

---

## Fase 0 — Bootstrap do projeto
**Dep:** nenhuma. **Entrega:** repo roda, `/health` responde, CI verde.

- `git init`. `pyproject.toml` (espelhar AMC: deps agno, fastapi, sqlalchemy,
  asyncpg, openai, pydantic-settings, unidecode, python-dateutil, structlog).
- Estrutura `src/veltron_agent/`: `__init__, main, config, logging, security,
  cache, metrics, usage, llm`.
- `config.py` Settings com env do PRD §14 (sem calendar).
- `main.py` FastAPI + `/health` + startup `init_schema`.
- `docker-compose.yml` (app + postgres). `.env.example`.
- Teste smoke: app sobe, `/health` 200.

**Aceite:** `docker compose up` ok, `pytest tests/test_smoke.py` verde.

---

## Fase 1 — Camada GHL + segurança
**Dep:** Fase 0. **Entrega:** fala com GHL real (token sandbox).

- `ghl/client.py` — HTTP client (PIT token, location_id, base_url, version).
- `ghl/conversations.py` — `search_conversations`, `get_messages`,
  `send_message` (texto + `attachments`). **`Type: SMS`**, mídia via attachments.
- `ghl/contacts.py` — `get_contact`, `add_note`, `remove_tag`, `add_tag`.
- `ghl/workflows.py` — `add_to_workflow`.
- `ghl/custom_values.py` — `get_custom_value`, `extract_value`.
- `security.py` — `require_secret` (webhook_secret).
- Testes: mock GHL (espelhar `tests/test_ghl_client.py`).

**Aceite:** smoke script envia msg de teste no WhatsApp via GHL.

---

## Fase 2 — Persistência
**Dep:** Fase 0. **Entrega:** estado e eventos gravam no Postgres. (paralelizável c/ Fase 1)

- `db/engine.py` — async engine + session factory.
- `db/models.py` — `Session` (JSONB), `AgentEvent` (envelope canônico),
  `Pricing`.
- `db/sessions.py` — `load`, `load_or_new`, `save`, `delete`, `init_schema`.
- `db/events.py` — `emit_event`, `compute_cost`, `seed_pricing` (preços
  gpt-4o-mini + whisper-1).
- Testes: round-trip session, emit event.

**Aceite:** `pytest tests/test_*` de db verde; tabelas criadas no startup.

---

## Fase 3 — Inventário + FAQ (Custom Value)
**Dep:** Fase 1. **Entrega:** modelos scooter carregam da base.

- Definir JSON de modelos no Custom Value (schema PRD §10) — seed de teste
  (`tests/fixtures/stock_mini.json`) com X11/X12/G22.
- `tools/inventory.py` — `load_inventory` (cache TTL 5min), `_normalize_vehicle`
  (schema scooter: modelo, cores, preco_varejo, preco_atacado, ficha_tecnica,
  fotos, videos, disponivel/status), `get_model_details`, `summarize`.
- `tools/faq.py` — `get_faq_raw` (Custom Value FAQ/objeções).
- `agent/templates.py` — `render_model_card`, `render_model_list` (preço/specs
  da base, nunca do LLM).
- Testes: load, normalize, filtro disponível, render card.

**Aceite:** `get_model_details("x11")` retorna ficha; card renderiza preço certo.

---

## Fase 4 — Updater (LLM #1) + schemas
**Dep:** Fase 2, 3. **Entrega:** extrai StateUpdate do turno.

- `agent/schemas.py` — `StateUpdate`, `Collected` (7 campos PRD §6),
  `SessionState`, `PRIORITY_FIELDS`, `compute_missing` (ramo lojista).
- `llm.py` — `parse_structured` (OpenAI structured output, temp 0).
- `agent/updater.py` — `run_updater`, `merge_into_state`. Prompt Veltron:
  amarração resposta curta, multi-info áudio, inferência, perfil consumidor/
  lojista, "modelo nominado vence origem", topics (endereco_galpao, fora_escopo,
  revenda_atacado, pedido_foto/video).
- Testes: extração perfil, finalidade, pagamento; amarração; topics handoff.

**Aceite:** suite updater verde (casos consumidor + lojista + endereço).

---

## Fase 5 — Planner determinístico + guards
**Dep:** Fase 4. **Entrega:** próxima pergunta + guards críticos.

- `agent/question_planner.py` — `plan_next_question`, `push_asked_field`
  (anti-repetição). Ordem PRIORITY Veltron.
- Guards (`orchestrator` ou módulo `guards.py`):
  - §7.1 endereço galpão → força `handoff_solicitado`.
  - §7.2 preço por perfil (varejo/atacado/None).
  - §7.3 anti-invenção (disponível/specs).
  - §7.4 identidade IA.
- Testes: cada guard isolado (espelhar `test_singular_guard`, novos
  `test_endereco_guard`, `test_preco_perfil`).

**Aceite:** guards verdes; endereço nunca vaza em nenhum caso de teste.

---

## Fase 6 — Time de agentes (ModeloExpert + Vera)
**Dep:** Fase 3, 4, 5. **Entrega:** gera resposta ao lead.

- `team/schemas.py` — `InventoryDecision`, `ModeloSelecionado`, `BubbleSequence`.
- `team/inventory_expert.py` — ModeloExpert (inventário no prompt, decide
  card/foto/vídeo, preço por perfil). `_validate_inventory_decision` (blindagem ID).
- `team/runner.py` — `detect_inventory_signal`, `run_team_turn`, retry,
  `build_vera_agent`, `_render_cards_from_decision`. Contrato anti-mentira.
- `team/vera.py` — `VERA_INSTRUCTIONS` (prompt mestre PRD §13) + `consultar_faq`.
- Testes: signal detection, decisão blindada, bubble compose.

**Aceite:** turno produz bolhas coerentes; mostra só modelo válido; preço certo
por perfil.

---

## Fase 7 — Orquestrador + preempção + inbound
**Dep:** Fase 1–6. **Entrega:** fluxo end-to-end.

- `orchestrator.py` — `_TASKS`, `cancel_existing`, `process_turn`,
  `_run_turn`/`_inner` (pipeline §5, sem booking), `_send_bubbles`
  (fotos/vídeos paralelos + bolhas com sleep), `shield`,
  `_dispatch_deterministic`, `_flush_usage_events`, auto-escalate-after-funnel.
- `tools/terminal.py` — `build_consolidated_note` (Veltron), `TERMINAL_REASONS`.
- `tools/handoff.py` — `encaminhar_para_priscila` (remove tag + nota + workflow).
- `audio/whisper.py` — `transcribe_url`.
- `endpoints/inbound.py` — webhook (tag-gate, burst, limpeza, áudio, dispatch).
- `endpoints/abandon.py` — fecha sessão.
- Testes: `test_inbound` (burst, áudio, noop), `test_handoff` end-to-end.

**Aceite:** `scripts/smoke_flow.py` simula conversa completa consumidor +
lojista + pedido endereço → handoff com nota.

---

## Fase 8 — Telemetria, métricas, deploy
**Dep:** Fase 7. **Entrega:** produção.

- `metrics.py` Prometheus (TURNS_TOTAL, HANDOFF_TOTAL, QUALIFICADOS_TOTAL,
  ABANDONED_TOTAL). `usage.py` sink.
- `agent_events` por LLM call + custo USD/BRL.
- `deploy/` Dockerfile, compose.prod, nginx, migrations.
- GHL: configurar Workflow "Customer Replied" (Wait 10s) → webhook; Workflow de
  handoff; tag `agente-ia`; Custom Values (stock + faq).
- Docs deploy.

**Aceite:** deploy staging; lead de tráfego pago real atendido ponta-a-ponta.

---

## Ordem / paralelização

```
F0
├─ F1 (GHL) ─┐
└─ F2 (DB)  ─┤
F3 (inventory) ← F1
F4 (updater)   ← F2,F3
F5 (planner+guards) ← F4
F6 (team)      ← F3,F4,F5
F7 (orchestrator+inbound) ← F1..F6
F8 (deploy)    ← F7
```

Caminho crítico: F0→F2→F4→F5→F6→F7→F8. F1/F3 paralelizáveis cedo.

## Riscos
- GHL Custom Value tem limite de tamanho → muitos modelos podem estourar. Mitigar:
  JSON enxuto, mídia por URL.
- gpt-4o-mini em PT-BR tool-calling: medir na F4/F6; subir p/ gpt-4o pontual se
  updater/ModeloExpert errarem.
- `attachments` SMS no GHL: validar envio de vídeo cedo (F1).
- Sem Redis: garantir 1 instância no deploy (F8).
