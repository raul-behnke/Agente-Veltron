"""Fase 6 — schemas do time (ModeloExpert + Vera)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

InventoryAction = Literal[
    "mostrar_lista",
    "mostrar_card",
    "enviar_foto",
    "enviar_video",
    "nao_mostrar",
]


class ModeloSelecionado(BaseModel):
    id: str
    modelo: str


class Recomendacao(BaseModel):
    """Modelo recomendado + o PORQUÊ serve à finalidade do lead (tom consultivo)."""

    id: str
    motivo: str = ""  # curto: por que esse modelo casa com a intenção do lead


class InventoryDecision(BaseModel):
    """Decisão do ModeloExpert — quais modelos/mídia mostrar."""

    action: InventoryAction = "nao_mostrar"
    modelos_selecionados: list[str] = Field(default_factory=list)  # ids
    recomendacoes: list[Recomendacao] = Field(default_factory=list)  # consultivo
    enviar_fotos_de: list[str] = Field(default_factory=list)  # ids
    enviar_videos_de: list[str] = Field(default_factory=list)  # ids
    texto_sugerido: str = ""
    motivo: str = ""


class BubbleSequence(BaseModel):
    """Resposta da Vera ao lead — bolhas curtas (≤3)."""

    abertura: str | None = None
    bolhas_extras: list[str] = Field(default_factory=list)
    fechamento: str = ""

    def to_bubbles(self, max_bubbles: int = 3) -> list[str]:
        """Achata em lista de bolhas, respeitando o limite."""
        out: list[str] = []
        if self.abertura:
            out.append(self.abertura.strip())
        out.extend(b.strip() for b in self.bolhas_extras if b.strip())
        if self.fechamento.strip():
            out.append(self.fechamento.strip())
        return out[:max_bubbles]
