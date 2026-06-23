"""Smoke end-to-end (manual). Requer .env com token GHL real.

Uso:
    python scripts/smoke_flow.py <contact_id> [mensagem]

Valida: carga de inventário (Custom Value STOCK) + envio real de mensagem
WhatsApp via GHL (aceite F1/F8). NÃO roda o pipeline LLM completo por padrão —
passe --full para acionar o orquestrador (consome OpenAI + envia ao lead real).
"""
from __future__ import annotations

import asyncio
import sys


async def main() -> None:
    if len(sys.argv) < 2:
        print("uso: python scripts/smoke_flow.py <contact_id> [mensagem] [--full]")
        raise SystemExit(2)

    contact_id = sys.argv[1]
    full = "--full" in sys.argv
    args = [a for a in sys.argv[2:] if a != "--full"]
    mensagem = args[0] if args else "Olá! Teste de conectividade do agente Veltron."

    from veltron_agent.tools import inventory

    models = await inventory.list_available()
    print(f"[stock] {len(models)} modelos disponíveis: {[m['modelo'] for m in models]}")

    if full:
        from veltron_agent import orchestrator
        from veltron_agent.db.sessions import init_schema

        await init_schema()
        print("[full] acionando pipeline completo…")
        await orchestrator._run_turn_inner(contact_id, mensagem, None)
        print("[full] turno concluído (veja o WhatsApp do lead).")
    else:
        from veltron_agent.ghl import conversations

        resp = await conversations.send_message(contact_id, mensagem)
        print(f"[send] messageId={resp.get('messageId') or resp}")


if __name__ == "__main__":
    asyncio.run(main())
