# Agente Veltron — Scooters

Agente conversacional de pré-atendimento, qualificação e follow-up para leads de
tráfego pago da Veltron Scooters (WhatsApp via GoHighLevel).

Arquitetura portada do blueprint AMC (`zoi_agent`): Inbound GHL → preempção por
contato → pipeline por turno (updater + ModeloExpert + Vera + orquestração
determinística) → persistência Postgres.

Ver `plan/PRD Técnico — Veltron (adequado ao blueprint AMC).md` e
`plan/PLANO_IMPLEMENTACAO.md`.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # preencher segredos
docker compose up -d   # postgres (porta 5433)
```

## Rodar

```bash
python -m veltron_agent.main      # ou: uvicorn veltron_agent.main:app --reload
curl localhost:8000/health
```

## Testes

```bash
pytest
```

## Status (fases — ver PLANO_IMPLEMENTACAO.md)

- [x] **F0** Bootstrap (config, FastAPI, /health, /metrics, docker, smoke)
- [ ] F1 Camada GHL
- [ ] F2 Persistência
- [ ] F3 Inventário + FAQ
- [ ] F4 Updater + schemas
- [ ] F5 Planner + guards
- [ ] F6 Time ModeloExpert + Vera
- [ ] F7 Orquestrador + inbound
- [ ] F8 Telemetria + deploy
