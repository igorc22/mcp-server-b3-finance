import os
from typing import Any, Dict, Optional
import brapi
from mcp_server_b3.core.models import Cotacao


class BrapiClient:
    """Cliente para a API da Brapi (brapi.dev)."""

    def __init__(self, api_key: Optional[str] = None, timeout: int = 10):
        self.api_key = api_key or os.getenv("BRAPI_TOKEN") or os.getenv("BRAPI_API_KEY")
        self.timeout = timeout
        self._client: Optional[brapi.Brapi] = None

    def _get_client(self) -> Optional[brapi.Brapi]:
        if not self.api_key:
            return None
        if self._client is None:
            self._client = brapi.Brapi(api_key=self.api_key, timeout=self.timeout, max_retries=1)
        return self._client

    def buscar_cotacao(self, ticker: str) -> Optional[Cotacao]:
        """Obtém cotação e dados resumidos da Brapi."""
        client = self._get_client()
        if not client:
            return None
        try:
            resp = client.quote.retrieve(tickers=ticker)
            if not resp or not resp.results:
                return None
            res = resp.results[0]
            preco = getattr(res, "regular_market_price", None)
            if preco is None:
                return None
            return Cotacao(
                ticker=ticker,
                nome_empresa=getattr(res, "long_name", None) or getattr(res, "short_name", None),
                preco_atual=float(preco),
                variacao_dia_pct=getattr(res, "regular_market_change_percent", None),
                minima_52s=getattr(res, "fifty_two_week_low", None),
                maxima_52s=getattr(res, "fifty_two_week_high", None),
                volume_dia=getattr(res, "regular_market_volume", None),
                fonte="Brapi",
            )
        except Exception:
            return None
