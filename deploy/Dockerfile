# Veltron Agent — imagem de produção
FROM python:3.11-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Deps primeiro (cache de camada)
COPY pyproject.toml ./
COPY src ./src
RUN pip install --upgrade pip && pip install .

# Usuário não-root
RUN useradd -m -u 10001 veltron && chown -R veltron:veltron /app
USER veltron

EXPOSE 8000

# 1 worker: estado de preempção (_TASKS) e cache TTL são in-process (sem Redis no MVP)
CMD ["uvicorn", "veltron_agent.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
