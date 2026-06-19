"""HTTP client GHL (Private Integration Token, single-tenant).

Headers fixos: Authorization Bearer PIT, Version. Retry em 429/5xx via tenacity.
Latência por operação no Prometheus (GHL_REQUEST_LATENCY).
"""
from __future__ import annotations

import time
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from veltron_agent.config import settings
from veltron_agent.logging import get_logger
from veltron_agent.metrics import GHL_REQUEST_LATENCY

log = get_logger(__name__)


class GHLError(RuntimeError):
    """Erro de chamada GHL com status + corpo."""

    def __init__(self, status: int, body: Any, *, operation: str) -> None:
        self.status = status
        self.body = body
        self.operation = operation
        super().__init__(f"GHL {operation} falhou ({status}): {body}")


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, GHLError):
        return exc.status == 429 or exc.status >= 500
    return False


class GHLClient:
    def __init__(
        self,
        *,
        token: str | None = None,
        location_id: str | None = None,
        base_url: str | None = None,
        version: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.token = token or settings.ghl_pit_token
        self.location_id = location_id or settings.ghl_location_id
        self.base_url = (base_url or settings.ghl_base_url).rstrip("/")
        self.version = version or settings.ghl_api_version
        self._client = client
        self._owned = client is None

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Version": self.version,
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                timeout=httpx.Timeout(30.0, connect=10.0),
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and self._owned:
            await self._client.aclose()
            self._client = None

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
        reraise=True,
    )
    async def request(
        self,
        method: str,
        path: str,
        *,
        operation: str,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        http = self._http()
        start = time.perf_counter()
        try:
            resp = await http.request(method, path, params=params, json=json)
        finally:
            GHL_REQUEST_LATENCY.labels(operation=operation).observe(
                time.perf_counter() - start
            )
        if resp.status_code >= 400:
            try:
                body = resp.json()
            except Exception:
                body = resp.text
            log.warning(
                "ghl_request_error",
                operation=operation,
                status=resp.status_code,
                body=body,
            )
            raise GHLError(resp.status_code, body, operation=operation)
        if not resp.content:
            return {}
        return resp.json()


_client: GHLClient | None = None


def get_client() -> GHLClient:
    global _client
    if _client is None:
        _client = GHLClient()
    return _client
