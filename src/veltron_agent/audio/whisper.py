"""Fase 7 — transcrição de áudio (whisper-1). Baixa a URL e transcreve."""
from __future__ import annotations

import httpx
import structlog

from veltron_agent.config import settings
from veltron_agent.llm import get_openai

log = structlog.get_logger(__name__)


async def transcribe_url(url: str) -> str:
    """Baixa o áudio da URL e transcreve via whisper-1. '' em falha."""
    try:
        async with httpx.AsyncClient(timeout=30) as http:
            resp = await http.get(url)
            resp.raise_for_status()
            audio_bytes = resp.content
    except Exception as e:  # noqa: BLE001
        log.error("whisper_download_failed", url=url, error=str(e))
        return ""

    try:
        client = get_openai()
        filename = url.split("/")[-1].split("?")[0] or "audio.ogg"
        result = await client.audio.transcriptions.create(
            model=settings.openai_model_whisper,
            file=(filename, audio_bytes),
        )
        return getattr(result, "text", "") or ""
    except Exception as e:  # noqa: BLE001
        log.error("whisper_transcribe_failed", url=url, error=str(e))
        return ""
