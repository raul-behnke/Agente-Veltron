# Deploy — Veltron Agent (Fase 8)

Stack: FastAPI (1 instância) + Postgres + nginx (TLS). Sem Redis no MVP — estado
de preempção e cache TTL são in-process, logo **uma única instância do app**.

## IDs GHL (location single-tenant)

| Recurso | ID / valor |
|---|---|
| Location | `jPNb2tFEI5ks4EqNxXRz` |
| Custom Value STOCK | `deJ76pqRgxrOSRQEDDIR` (`{{ custom_values.stock }}`) |
| Custom Value FAQ | `sVMxSoGlxs81rKNNmQIZ` (`{{ custom_values.faq }}`) |
| Base API | `https://services.leadconnectorhq.com` |
| API version | `2021-07-28` |
| Tag de gate | `agente-ia` |

> ⚠ O PIT token NÃO fica em arquivo versionado. Definir só em `.env` (server).
> O token que vazou no `faq-Scooters.html` deve ser **rotacionado** no painel GHL.

## Passos

1. **`.env`** na raiz (a partir de `.env.example`), preenchendo:
   - `OPENAI_API_KEY`, `GHL_PIT_TOKEN` (rotacionado), `WEBHOOK_SECRET` (forte).
   - `GHL_STOCK_CUSTOM_VALUE_ID=deJ76pqRgxrOSRQEDDIR`
   - `GHL_FAQ_CUSTOM_VALUE_ID=sVMxSoGlxs81rKNNmQIZ`
   - `GHL_HANDOFF_WORKFLOW_ID=<id do workflow de handoff>`
   - `DATABASE_URL=postgresql+asyncpg://veltron:<senha>@postgres:5432/veltron_agent`
2. **Certificados TLS** em `deploy/certs/{fullchain,privkey}.pem`.
3. **Subir**: `docker compose -f deploy/compose.prod.yml up -d --build`.
   - Schema (`init_schema`) e `seed_pricing` rodam no startup.
4. **Healthcheck**: `GET /health` → `{"status":"ok","db":true}`.

## Configuração no GHL

1. **Custom Values**: STOCK e FAQ já criados (ver IDs acima). Atualizar STOCK
   re-`PUT`ando `scripts/seed/stock_veltron.json` quando o catálogo mudar.
2. **Tag** `agente-ia`: aplicada ao contato → habilita o agente (tag-gate).
3. **Workflow "Customer Replied"** (inbound):
   - Trigger: Customer Replied (canal WhatsApp).
   - Ação: **Wait 10s** (debounce de mensagens fragmentadas) → Webhook
     `POST https://<host>/inbound?secret=<WEBHOOK_SECRET>` com o payload do contato/mensagem.
4. **Workflow de handoff** (`GHL_HANDOFF_WORKFLOW_ID`): notifica Priscila;
   acionado por `add_to_workflow` no encaminhamento.
5. **Endpoint de abandono** (opcional): job/CRM chama
   `POST /sessions/{contact_id}/abandon?secret=<WEBHOOK_SECRET>` para fechar sessão fria.

## Smoke (aceite)

```bash
# conectividade GHL + carga de stock (não aciona LLM):
python scripts/smoke_flow.py <contact_id>

# fluxo completo (consome OpenAI, envia ao lead real):
python scripts/smoke_flow.py <contact_id> "quero uma scooter" --full
```

## Métricas

`GET /metrics` (Prometheus): `veltron_turns_total`, `veltron_handoff_total`,
`veltron_qualificados_total`, `veltron_abandoned_total`, latências LLM/GHL.
Custo por chamada (USD/BRL) em `agent_events`. nginx restringe `/metrics` à rede interna.

## Pendências de negócio

- **`preco_atacado`** dos 6 modelos: `null` no seed → lojista cai para varejo.
  Donos precisam confirmar valores de atacado antes de habilitar o fluxo lojista.
