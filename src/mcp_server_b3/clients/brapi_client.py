import logging
import os

import brapi

from mcp_server_b3.clients.erros import e_nao_encontrado, falha_de_fonte
from mcp_server_b3.core.logs import registrar_evento
from mcp_server_b3.core.models import Cotacao


class BrapiClient:
    """Cotação pela Brapi. Sem token, devolve None e o serviço cai no yfinance."""

    def __init__(self, api_key: str | None = None, timeout: int = 10):
        chave = api_key or os.getenv("BRAPI_TOKEN") or os.getenv("BRAPI_API_KEY") or ""
        self.api_key = chave.strip() or None
        self.timeout = timeout
        self._client: brapi.Brapi | None = None

    def _get_client(self) -> brapi.Brapi | None:
        if not self.api_key:
            return None
        if self._client is None:
            self._client = brapi.Brapi(api_key=self.api_key, timeout=self.timeout, max_retries=1)
        return self._client

    def buscar_cotacao(self, ticker: str) -> Cotacao | None:
        """Preço, variação do dia, faixa de 52 semanas e volume. None se faltar token, ticker ou preço."""
        client = self._get_client()
        if not client:
            registrar_evento(logging.DEBUG, "brapi_sem_token")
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
        except Exception as exc:
            if e_nao_encontrado(exc):
                return None
            raise falha_de_fonte("Brapi", "buscar_cotacao", exc, ticker=ticker) from exc
