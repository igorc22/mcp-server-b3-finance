from typing import Any, Dict, List, Optional
import pandas as pd
import yfinance as yf
from mcp_server_b3.core.models import Cotacao, IndicadoresFundamentalistas


class YFinanceClient:
    """Cliente para consulta via Yahoo Finance (yfinance)."""

    @staticmethod
    def _format_ticker(ticker: str) -> str:
        t = ticker.strip().upper()
        if not t.endswith(".SA") and not t.startswith("^"):
            return f"{t}.SA"
        return t

    def buscar_cotacao(self, ticker: str) -> Optional[Cotacao]:
        """Obtém cotação do Yahoo Finance."""
        simbolo = self._format_ticker(ticker)
        try:
            ativo = yf.Ticker(simbolo)
            info = ativo.info
            preco = info.get("currentPrice") or info.get("regularMarketPrice")
            if preco is None:
                return None

            variacao = None
            if "regularMarketChangePercent" in info and info["regularMarketChangePercent"] is not None:
                variacao = float(info["regularMarketChangePercent"]) * 100

            return Cotacao(
                ticker=ticker.upper().replace(".SA", ""),
                nome_empresa=info.get("longName") or info.get("shortName"),
                preco_atual=float(preco),
                variacao_dia_pct=variacao,
                minima_52s=info.get("fiftyTwoWeekLow"),
                maxima_52s=info.get("fiftyTwoWeekHigh"),
                volume_dia=info.get("regularMarketVolume"),
                fonte="YFinance",
            )
        except Exception:
            return None

    def buscar_indicadores(self, ticker: str) -> Optional[IndicadoresFundamentalistas]:
        """Obtém múltiplos e métricas fundamentalistas."""
        simbolo = self._format_ticker(ticker)
        try:
            ativo = yf.Ticker(simbolo)
            info = ativo.info
            pl = info.get("trailingPE") or info.get("forwardPE")
            pvp = info.get("priceToBook")
            dy = (info.get("dividendYield") or 0.0) * 100 if info.get("dividendYield") else None
            roe = (info.get("returnOnEquity") or 0.0) * 100 if info.get("returnOnEquity") else None
            lpa = info.get("trailingEps")
            ev_ebitda = info.get("enterpriseToEbitda")
            margem = (info.get("profitMargins") or 0.0) * 100 if info.get("profitMargins") else None

            return IndicadoresFundamentalistas(
                ticker=ticker.upper().replace(".SA", ""),
                preco_sobre_lucro=pl,
                preco_sobre_vp=pvp,
                dividend_yield_pct=dy,
                roe_pct=roe,
                lucro_por_acao=lpa,
                ev_ebitda=ev_ebitda,
                margem_liquida_pct=margem,
                divida_liquida_ebitda=None,
                fonte="YFinance",
            )
        except Exception:
            return None

    def buscar_historico(self, ticker: str, periodo: str = "1mo") -> List[Dict[str, Any]]:
        """Retorna histórico diário de cotações."""
        simbolo = self._format_ticker(ticker)
        try:
            ativo = yf.Ticker(simbolo)
            hist = ativo.history(period=periodo)
            if hist.empty:
                return []
            resultado = []
            for data, linha in hist.iterrows():
                resultado.append({
                    "data": data.strftime("%Y-%m-%d"),
                    "abertura": round(float(linha.get("Open", 0)), 2),
                    "maxima": round(float(linha.get("High", 0)), 2),
                    "minima": round(float(linha.get("Low", 0)), 2),
                    "fechamento": round(float(linha.get("Close", 0)), 2),
                    "volume": int(linha.get("Volume", 0)),
                })
            return resultado
        except Exception:
            return []
