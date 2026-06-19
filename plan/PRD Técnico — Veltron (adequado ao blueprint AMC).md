# PRD Técnico — Agente Conversacional Veltron Scooters
## (Adequado ao blueprint do projeto de referência AMC / `zoi_agent`)

> Este documento **substitui** o PRD inicial nos pontos de arquitetura. A base
> de engenharia passa a ser a arquitetura provada em produção do agente AMC
> (`zoi_agent`): Inbound via GHL, Preempção por contato, Pipeline por turno com
> LLMs especializados + orquestração determinística, e Persistência própria em
> Postgres. O domínio (carros seminovos → scooters elétricas) e as regras de
> negócio Veltron (§6 do PRD original) são mapeados sobre esse esqueleto.
>
> **Regra de adaptação:** "igual ao AMC, exceto onde o domínio scooter / regras
> Veltron obrigam diferente". Cada divergência está marcada como **[Δ Veltron]**.

---

## 0. Decisões travadas (entrevista grill-me)

| # | Decisão | Valor |
|---|---|---|
| 1 | Canal de entrega | GHL (LeadConnector), `Type: SMS`, mídia via `attachments` do endpoint send-a-new-message |
| 2 | Inbound | Webhook nativo GHL (Workflow → trigger "Customer Replied" → POST) |
| 3 | Auth GHL | Private Integration Token (`ghl_pit_token`) + `location_id` único |
| 4 | Debounce | **Wait 10s no GHL Workflow** + burst aggregation no backend + preempção. Sem timer no backend. |
| 5 | Preempção | `cancel-and-restart`: novo turno cancela `asyncio.Task` anterior do mesmo `contact_id`. Envio sob `asyncio.shield`. |
| 6 | Fronteira de concatenação | Todas as inbound **desde a última outbound** (`extract_inbound_burst`) |
| 7 | Estado de lock/preempção | **Dict em memória** (`_TASKS`), 1 instância. Redis **não** necessário no MVP. |
| 8 | Storage do agente | AGNO roda **stateless**; contexto remontado a cada turno do histórico GHL + `SessionState`. Sem AGNO PostgresDb. |
| 9 | Persistência | Postgres próprio: `sessions` (JSONB), `agent_events` (append-only), `pricing`. |
| 10 | Classificação | LLM `updater` dedicado (structured output) + planner determinístico. Não é um único agente com tools. |
| 11 | Modelo LLM | `gpt-4o-mini` em todos os componentes (configurável por componente) |
| 12 | Arquitetura | Blueprint AMC inteiro adotado |

**Decisões fechadas (entrevista):**
- **Persona sem nome próprio.** O agente nunca diz um nome. Se questionado, responde
  apenas "sou um assistente da equipe Veltron". `Vera`/`vera-veltron` permanece só
  como identificador interno de código/telemetria, nunca exposto ao lead. [Δ Veltron]
- **Preço de atacado:** a IA **informa** `preco_atacado` quando `perfil=lojista`
  está confirmado **e** o preço existe na base. **Negociação** / condição especial
  de atacado → handoff para Priscila.
- **Funil completo (7 campos):** `perfil, finalidade, modelo_interesse,
  modelo_interesse_confirmado, forma_pagamento, cidade, nome`.

---

## 1. Visão geral

Agente conversacional de **pré-atendimento, qualificação e follow-up** para leads
de tráfego pago da Veltron Scooters (scooters/motos elétricas, Rio de Janeiro).
Atende no WhatsApp (via GHL), qualifica, apresenta modelos disponíveis, informa
preço/specs/mídia **somente quando estão na base**, e escala para a **Priscila
Moraes** nos momentos comerciais sensíveis.

**Princípio central (inalterado do PRD original):**
> A IA conduz até o interesse real. Negociação sensível, endereço, visita,
> retirada e fechamento ficam com humano.

**Framework:** AGNO (agentes stateless por turno) + FastAPI + Postgres + GHL.

---

## 2. Arquitetura (blueprint AMC)

```text
WhatsApp (lead)
   ↓
GHL — recebe msg, Workflow "Customer Replied" (Wait 10s) → POST webhook
   ↓
FastAPI  /webhook/inbound
   ↓  (tag-gate: contato tem tag `agente-ia`?)
GHL API: search_conversations → get_messages
   ↓  burst aggregation (inbound desde última outbound) + limpeza markers + Whisper(áudio)
process_turn(contact_id, texto)   ← PREEMPÇÃO: cancela task anterior do contato
   ↓
PIPELINE POR TURNO:
   1) load SessionState (Postgres sessions JSONB)  → se terminal_reason: ignora
   2) fetch histórico GHL
   3) updater LLM        → StateUpdate (intent, topics, sentiment, perfil, handoff…)
   4) merge_into_state
   5) plan_next_question (determinístico)           → próxima pergunta do funil
   6) dispatch_deterministic (tom, guards, FAQ inject, foco de modelo)
   7) GUARDS CRÍTICOS (endereço galpão, preço por perfil, anti-invenção)
   8) run_team_turn:
        ModeloExpert LLM  → InventoryDecision (quais modelos/mídia/preço)
        Vera LLM          → BubbleSequence (resposta ao lead)
   9) compose bubbles → asyncio.shield(send_bubbles → GHL)  (fotos/vídeos primeiro)
  10) terminal? → encaminhar_para_priscila (remove tag + nota + workflow GHL)
  11) save SessionState
   ↓
Logs / agent_events (telemetria + custo)
```

### 2.1 Componentes (mapa AMC → Veltron)

| Componente AMC | Veltron | Mudança |
|---|---|---|
| `endpoints/inbound.py` | igual | Whisper opcional (áudio WhatsApp) |
| `orchestrator.py` (preempção + pipeline) | igual | remove etapas de booking/calendar |
| `agent/updater.py` | igual, schema novo | campos de funil Veltron (§6) |
| `agent/question_planner.py` | igual | ordem PRIORITY Veltron |
| `team/inventory_expert.py` (EstoqueExpert) | **ModeloExpert** | scooters; preço varejo/atacado por perfil |
| `team/patricia.py` (responder) | **Vera** | prompt mestre Veltron (§13) |
| `tools/handoff.py` + `tools/terminal.py` | igual | destino = Priscila; terminal reasons sem agendamento |
| `tools/inventory.py` | igual | GHL Custom Value JSON de modelos |
| `tools/calendar.py` | **REMOVIDO no MVP** | sem agendamento (§6.2 PRD) |
| `audio/whisper.py` | igual | transcrição de áudios |
| `db/*` (sessions, events, pricing) | igual | — |
| `endpoints/abandon.py` | igual | fecha sessão; follow-up via workflow GHL |

---

## 3. Inbound (`/webhook/inbound`)

Idêntico ao AMC. Passos:

1. GHL Workflow ("Customer Replied", **Wait 10s**) dispara POST com `contact_id`.
2. **Tag-gate:** processa só se contato tem tag `agente-ia` (`ghl_tag_agent_gate`).
   Remover a tag = agente para de responder aquele lead (usado no handoff).
3. `search_conversations(contact_id)` → `conv_id`. Se última msg não for `inbound`
   (foi a gente enviando), **200 noop**.
4. `get_messages(conv_id)` → histórico.
5. **Burst aggregation** (`extract_inbound_burst`): concatena todas as inbound
   desde a última outbound. Lead que fragmenta em 4 balões vira 1 entrada.
6. Limpeza: strip `Received on 📱[...]`, markers `> Voice Note <`/`> Image <`,
   quote `↪︎`.
7. **Áudio** → Whisper transcreve e concatena. **Imagem/doc sem texto** → noop.
8. Guarda anti-eco: se há outbound posterior ao último inbound, ignora (webhook
   atrasado).
9. `process_turn(contact_id, texto)` — **não aguarda** o pipeline terminar.

**[Δ Veltron]:** mensagem só com emoji ainda processa; áudio é esperado (leads de
tráfego pago mandam muito áudio). Imagem do lead (ex: foto de outra scooter) →
no MVP, noop (não há visão); pode entrar em v2.

---

## 4. Preempção (`orchestrator._TASKS`)

- `_TASKS: dict[contact_id, asyncio.Task]` **em memória**.
- `process_turn` chama `cancel_existing(contact_id)` antes de criar a nova task.
- A última mensagem do lead sempre vence; nunca responde 2×.
- O **envio** roda sob `asyncio.shield` → resposta já em voo não é cancelada
  (evita enviar metade e abortar).
- Guard de terminal: se `SessionState.terminal_reason` está setado (handoff já
  feito / humano assumiu), o turno é **ignorado** — agente fica em silêncio.

**[Δ Veltron]:** 1 instância no MVP (in-memory ok). Para escalar (>1 worker /
autoscale), migrar `_TASKS` + tag-gate para Redis. **Não** no MVP.

---

## 5. Pipeline por turno

Sequência exata (`orchestrator._run_turn_inner`), com remoções do agendamento:

1. `load_or_new(contact_id)` → `SessionState`. Se `terminal_reason`: return.
2. `_fetch_history` (GHL, limit 100). Persiste `conversation_id`.
3. `run_updater(history, state, last_message)` → `StateUpdate` (§6).
4. `merge_into_state`.
5. `plan_next_question` (determinístico) → próxima pergunta do funil.
6. `dispatch_deterministic` → `tom_turno`, `acknowledge_hint`, foco de modelo
   (`vehicle_in_focus` → `modelo_in_focus`), `faq_yaml` injetado quando dúvida.
7. **Guards críticos Veltron** (§7) — endereço, preço, anti-invenção.
8. `run_team_turn` → ModeloExpert (se sinal) + Vera → `BubbleSequence`.
9. `_enforce_singular_question` (1 modelo apresentado → pergunta no singular).
10. `shield(send_bubbles)`: fotos/vídeos paralelos primeiro, depois bolhas com
    sleep aleatório (0.6–1.2s) entre elas (efeito humano).
11. Terminal → `encaminhar_para_priscila` (§9).
12. `save(contact_id, state)`. Métrica `TURNS_TOTAL`.

**Removido do AMC no MVP:** `propose_slots`, `find_exact_slot`, `book_appointment`,
toda a lógica `chosen_slot_iso`/`appointment`/`qualificado_agendado`.

---

## 6. Schema de estado — `updater` (StateUpdate / SessionState)

[Δ Veltron] — substitui os campos de carro/troca do AMC.

```python
Stage    = Literal["abertura","descoberta","apresentacao","fechamento","fechado"]
Sentiment= Literal["neutro","positivo","negativo","irritado"]
Intent   = Literal["qualificar","duvida","apresentar","pedido_humano","opt_out"]
Topic    = Literal[
    "duvida_operacional",      # processo, pagamento, frete, garantia
    "ver_outros_modelos",
    "pedido_foto",
    "pedido_video",
    "endereco_galpao",         # SUPREMO → guard de handoff (§7)
    "revenda_atacado",         # lojista quer condição atacado → handoff
    "fora_escopo",             # desconto, financiamento, negociação
]

class Collected(BaseModel):
    nome: str | None = None
    perfil: Literal["consumidor_final","lojista"] | None = None     # CRÍTICO: define varejo/atacado
    finalidade: Literal["uso_proprio","trabalho","lazer","revenda"] | None = None
    modelo_interesse: str | None = None
    modelo_interesse_confirmado: bool = False
    forma_pagamento: Literal["pix","cartao","a_vista","crediario"] | None = None
    cidade: str | None = None
    # Campos extras lojista (preenchidos só se perfil=lojista):
    cnpj: str | None = None
    ja_trabalha_motos: bool | None = None
    quantidade_unidades: int | None = None

# Ordem PRIORITY do funil (consumidor final):
PRIORITY_FIELDS = (
    "perfil",            # 1º — destrava todo o resto (preço/fluxo)
    "finalidade",
    "modelo_interesse",
    "modelo_interesse_confirmado",
    "forma_pagamento",
    "cidade",
    "nome",
)
# Lojista: após perfil=lojista → ramo (cnpj, ja_trabalha_motos, quantidade_unidades) → handoff atacado.
```

`StateUpdate` mantém a forma do AMC: `stage, collected, missing, next_action,
sentiment, intent, topics, should_handoff, handoff_reason, pode_handoff,
terminal_reason, escalacao_pendente_motivo_set, humano_solicitado_count_delta,
ai_identity_asked_count_delta, photo_target_external_id` (+ `video_target_external_id`
[Δ Veltron]).

`SessionState` (JSONB): `stage, greeted, conversation_id, modelo_origem,
collected, models_shown, last_card_external_id, humano_solicitado_count,
ai_identity_asked_count, last_sentiment, terminal_reason,
escalacao_pendente_motivo, created_at, updated_at`.

**Reaproveita do updater AMC** (valioso, mantém): amarração de resposta curta à
última pergunta; extração multi-info em áudio; inferência contextual de alta
confiança; "modelo nominado vence origem do anúncio"; conservadorismo
anti-invenção.

---

## 7. Guards críticos Veltron (determinísticos)

Estes guards **não** dependem do humor do LLM — rodam no orquestrador (§5.7),
implementando as regras §6 do PRD original.

### 7.1 Endereço do galpão — SUPREMO
- Keyword/intent detector: "onde fica", "endereço", "posso ir", "loja física",
  "buscar aí", "test ride", "retirar onde" → `topics` inclui `endereco_galpao`.
- Ação: **nunca** revela endereço. Vera responde com o texto seguro (§6.1 PRD) e
  o orquestrador seta `terminal_reason="handoff_solicitado"`,
  `handoff_reason="pediu endereço/visita/retirada"`.

### 7.2 Preço por perfil
- `consumidor_final` → ModeloExpert só expõe `preco_varejo`.
- `lojista` confirmado → pode expor `preco_atacado` **se presente na base**;
  qualquer **negociação** ("aceita menos?", condição especial) → handoff.
- `perfil=None` → **não** dá preço ainda; primeiro qualifica o perfil.

### 7.3 Anti-invenção (estoque / specs)
- Disponibilidade: só afirma `disponivel=true` se o modelo está marcado
  disponível na base. Senão → respostas canned (§6.4 PRD: "lote acabou" /
  "não tenho confirmação, vou encaminhar").
- Specs: ModeloExpert só usa campos presentes na `ficha_tecnica`. Spec ausente
  (ex: autonomia não cadastrada) → não inventa; Vera escala (§6.5 PRD).
- Blindagem de ID idêntica ao AMC (`_validate_inventory_decision`): filtra
  `external_id` inexistente, degrada `mostrar_card_*` sem modelo válido para
  `nao_mostrar`. Anti-alucinação de modelo.

### 7.4 Identidade IA
- Não se apresenta como IA nem com nome próprio (§6.6 PRD). Se questionado
  diretamente ("você é robô?", "tô falando com atendente?"), responde a frase
  transparente do PRD: "sou um assistente da equipe Veltron... posso te
  encaminhar para uma pessoa do time". Nunca revela nome próprio.

---

## 8. Time de agentes (`run_team_turn`)

Dois agentes sequenciais (sem AGNO Team Coordinate, igual ao AMC pós-refator):

1. **ModeloExpert** (quando `detect_inventory_signal` dispara): recebe o
   inventário inteiro no prompt + perfil do lead → devolve `InventoryDecision`
   (`action`, `modelos_selecionados[]`, `enviar_fotos_de`, `enviar_videos_de`,
   `texto_sugerido`, `motivo`). Validação blindada + 1 retry.
2. **Vera** (sempre): recebe payload base + `inventory_decision` validada →
   devolve `BubbleSequence` (`abertura?`, `bolhas_extras[]`, `fechamento`).
   Contrato duro anti-mentira: se não há cards inseridos, proíbe "separei
   opções"/"olha essas". Tool `consultar_faq`.

`detect_inventory_signal` (determinístico): dispara em `intent="apresentar"`,
topics `ver_outros_modelos`/`pedido_foto`/`pedido_video`, 1º turno com
`modelo_origem`, ou keyword de modelo na mensagem.

Cards renderizados por template determinístico (`render_model_card`,
`render_model_list`) — preço/specs vêm da base, não do LLM.

---

## 9. Handoff → Priscila (`encaminhar_para_priscila`)

Idêntico ao AMC (`tools/handoff.py`), destino = Priscila:

1. **Remove tag** `agente-ia` (agente cala nesse contato).
2. **Nota consolidada** no contato GHL (`build_consolidated_note`) — formato §7.3
   do PRD original, adaptado:
   ```
   [VELTRON] Qualificação — {terminal_reason}
   Data: ...
   Lead: {nome}        Telefone: {phone}
   Perfil: {consumidor_final|lojista}   Finalidade: {...}
   Modelo de interesse: {...}
   Pagamento: {...}     Cidade: {...}
   (lojista) CNPJ / já trabalha c/ motos / qtd unidades
   Motivo do handoff: {handoff_reason}
   Resumo: {2–4 linhas}
   ```
3. **Add ao workflow** GHL de handoff (`ghl_handoff_workflow_id`) → notifica
   Priscila (que repassa a Mário/Luiz/esposo/parceiro).

### 9.1 Gatilhos (15 do §7.2 PRD) → mapeamento
- Endereço/visita/retirada/test ride → guard §7.1 → `handoff_solicitado`.
- Fechar compra / negociar / desconto / atacado / >1 unidade / financiamento /
  crediário → `topics` `fora_escopo`/`revenda_atacado` → `escalacao_pendente_motivo`;
  escala ao completar funil (igual AMC: `auto_escalate_after_funnel`).
- Pergunta técnica sem base → Vera escala (§7.3).
- Pediu humano (2ª vez) / opt-out / reclamação → `handoff_solicitado` imediato.

### 9.2 Terminal reasons [Δ Veltron]
```python
TERMINAL_REASONS = {
    "qualificado_handoff",   # funil ok + lead quente, passou pra Priscila (= AMC qualificado_sem_agenda)
    "handoff_solicitado",    # pediu humano/endereço/desconto/atacado/fora-escopo
    "handoff_erro",          # falha técnica (updater/team) → escala defensivo
    "abandonado",            # sessão fechada por inatividade (CRM trata follow-up)
}
# REMOVIDO: qualificado_agendado (sem agendamento no MVP)
```

---

## 10. Persistência (Postgres próprio)

[Δ vs §11 do PRD original] — substitui as 5 tabelas relacionais por:

- **`sessions`** — `contact_id PK, state JSONB, terminal_reason, created_at,
  updated_at`. **Fonte de verdade do estado do lead** (substitui `leads`).
- **`agent_events`** — append-only, envelope canônico (event_id, event_type,
  client, agent, contact_id, conversation_id, occurred_at, payload + denorm de
  tokens/custo). Cobre analytics/auditoria de mensagens e handoffs (substitui
  `conversations`, `messages`, `handoffs` para fins analíticos).
- **`pricing`** — custo por modelo+kind (input/output/whisper) para cálculo USD/BRL.

**Mensagens brutas:** o GHL é o system-of-record (histórico fica no GHL,
buscado por API a cada turno). Não duplicamos `messages` para contexto — só
emitimos `agent_events` para telemetria.

**Inventário de modelos:** **GHL Custom Value** JSON (`ghl_stock_custom_value_id`)
— é a "planilha manual" do §6.4 do PRD. Schema por modelo [Δ Veltron]:
```json
{
  "id": "x11",
  "modelo": "X11",
  "status": "ATIVO",
  "disponivel": true,
  "cores": ["preta","vermelha"],
  "preco_varejo": 7000,
  "preco_atacado": 6500,
  "ficha_tecnica": {"autonomia":"...","potencia":"...","bateria":"...","velocidade":"..."},
  "fotos": ["https://..."],
  "videos": ["https://..."],
  "observacao": "Consultar lote atual antes de confirmar retirada."
}
```
Cache TTL 5min (`stock_cache_ttl_seconds`). FAQ/objeções: outro Custom Value
(`ghl_faq_custom_value_id`).

> AGNO **não** persiste sessão (sem PostgresDb): a cada turno o contexto é
> remontado de `SessionState` + histórico GHL. Isso supera a decisão anterior de
> usar AGNO PostgresDb.

---

## 11. Estados do lead

```text
abertura → descoberta → apresentacao → fechamento → fechado
```
(`SessionState.stage`). Regressão permitida (lead volta a "ver outros modelos").
Terminal real registrado em `terminal_reason` (§9.2). O funil de "temperatura"
do PRD (novo/curioso/interessado/quente) é **derivado** de `stage` + `intent` +
gatilhos, não um enum separado — evita dupla verdade.

---

## 12. Follow-up

[Δ Veltron] No MVP, follow-up de lead frio é **GHL Workflow** (nurture), não
lógica do agente. O endpoint `/sessions/{contact_id}/abandon` fecha a sessão
(`terminal_reason="abandonado"`, sem nota/workflow de handoff) — o CRM dispara
o follow-up. Agente reativa se o lead responder (tag `agente-ia` ainda presente).

---

## 13. Prompt mestre (Vera) — base

Reusa o §14 do PRD original como `instructions` da Vera (nome interno do
componente responder), com os ajustes:
- Persona **sem nome próprio**: "assistente da equipe Veltron". Não diz que é IA
  no início; só responde a frase transparente se questionado (§7.4).
- Consome `inventory_decision`, `tom_turno`, `acknowledge_hint`, `faq_yaml`,
  `modelo_in_focus`.
- Respostas curtas (≤3 bolhas, `responder_max_bubbles=3`), sempre terminando com
  pergunta que avança o funil.
- Contrato anti-mentira de apresentação (§8).
- Guards §7 são reforçados no prompt **e** garantidos no código (dupla camada).

O **updater** tem prompt próprio (extração de estado, §6), separado da Vera.

---

## 14. Config (`.env` / Settings) — [Δ Veltron]

```
# LLM
OPENAI_API_KEY=...
OPENAI_MODEL_UPDATER=gpt-4o-mini
OPENAI_MODEL_VERA=gpt-4o-mini
OPENAI_MODEL_MODELO_EXPERT=gpt-4o-mini
OPENAI_MODEL_WHISPER=whisper-1

# GHL
GHL_PIT_TOKEN=...
GHL_LOCATION_ID=...
GHL_STOCK_CUSTOM_VALUE_ID=...
GHL_FAQ_CUSTOM_VALUE_ID=...
GHL_HANDOFF_WORKFLOW_ID=...
GHL_TAG_AGENT_GATE=agente-ia

# Server / DB
WEBHOOK_SECRET=...
DATABASE_URL=postgresql+asyncpg://veltron:...@.../veltron_agent
APP_TIMEZONE=America/Sao_Paulo

# Telemetria
CLIENT=veltron
AGENT_NAME=vera-veltron
```
Removidos (sem agendamento): `GHL_CALENDAR_ID`, `GHL_APPOINTMENT_DURATION_MIN`.

---

## 15. MVP — escopo

**Tem:** inbound GHL + burst + Whisper; preempção; updater + planner; ModeloExpert
+ Vera; consulta de modelos (Custom Value); preço por perfil; FAQ/objeções; mídia
(foto/vídeo); guards §7; handoff Priscila (tag+nota+workflow); follow-up via
workflow; `sessions`+`agent_events`+`pricing`; logs/métricas.

**Não tem (igual PRD §16 + AMC stripped):** agendamento/calendar; simulação real
de financiamento; ERP; distribuição automática entre vendedores; portal de
gestão; aprendizado sem revisão; Redis/multi-instância; visão de imagem do lead.

---

## 16. Critérios de aceite (§15 PRD original) — mapeados

- Atendimento inicial: saudação, identifica `perfil` e `finalidade`, não se
  apresenta como IA → validado por testes do updater + Vera.
- Consulta de modelos: só modelos `ATIVO`/`disponivel`, preço correto por perfil,
  sem inventar cor/spec, informa indisponibilidade → guards §7 + blindagem ID.
- Handoff: escala em endereço/visita/intenção, gera nota clara, não prende lead
  quente → guard §7.1 + `encaminhar_para_priscila`.
- Segurança comercial: não revela galpão, sem agendamento auto, sem inventar
  entrega/financiamento/lote → guards §7 (código + prompt).

Espelha a suíte de testes AMC (`tests/test_inbound`, `test_handoff`,
`test_inventory`, `test_photos`, `test_faq`, `test_singular_guard`,
`test_canonical_envelope`) adaptada ao domínio Veltron.

---

## 17. Itens pendentes do cliente (checklist §18 PRD)

Inalterado, alimenta o **Custom Value** de inventário e o de FAQ. Crítico para os
guards anti-invenção: sem ficha técnica/preço/disponibilidade na base, a Vera
escala em vez de responder.
```
