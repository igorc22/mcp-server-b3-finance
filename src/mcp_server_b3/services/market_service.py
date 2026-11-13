from typing import Any, Dict, List, Optional
from mcp_server_b3.clients.brapi_client import BrapiClient
from mcp_server_b3.clients.yfinance_client import YFinanceClient
from mcp_server_b3.core.exceptions import TickerNaoEncontradoError
from mcp_server_b3.core.formatting import sanitizar_ticker
from mcp_server_b3.core.models import Cotacao, IndicadoresFundamentalistas, ResultadoAnomalia


class MarketService:
    """Serviço de inteligência e dados de mercado acionário da B3."""

    TOLERANCIA_LPA = 0.10  # 10% de tolerância entre Preço/LPA e P/L

    def __init__(self, brapi_client: Optional[BrapiClient] = None, yfinance_client: Optional[YFinanceClient] = None):
        self.brapi = brapi_client or BrapiClient()
        self.yfinance = yfinance_client or YFinanceClient()

    def obter_cotacao(self, ticker: str) -> Cotacao:
        """Obtém cotação com fallback automático: Brapi -> YFinance."""
        s_ticker = sanitizar_ticker(ticker)
        if not s_ticker:
            raise TickerNaoEncontradoError(ticker)

        # 1. Tenta Brapi
        cotacao = self.brapi.buscar_cotacao(s_ticker)
        if cotacao:
            return cotacao

        # 2. Fallback YFinance
        cotacao_yf = self.yfinance.buscar_cotacao(s_ticker)
        if cotacao_yf:
            return cotacao_yf

        raise TickerNaoEncontradoError(s_ticker)

    def obter_indicadores(self, ticker: str) -> IndicadoresFundamentalistas:
        """Obtém indicadores fundamentalistas e valida coerência entre LPA e P/L."""
        s_ticker = sanitizar_ticker(ticker)
        indicadores = self.yfinance.buscar_indicadores(s_ticker)
        if not indicadores:
            raise TickerNaoEncontradoError(s_ticker)

        # Validação de coerência do LPA em relação ao P/L
        cotacao = self.yfinance.buscar_cotacao(s_ticker)
        if cotacao and indicadores.lucro_por_acao and indicadores.preco_sobre_lucro:
            preco = cotacao.preco_atual
            lpa = indicadores.lucro_por_acao
            pl = indicadores.preco_sobre_lucro
            if lpa > 0 and pl > 0:
                calc_pl = preco / lpa
                # Se divergir mais que a tolerância, anula LPA para evitar contradições
                if abs(calc_pl - pl) / pl > self.TOLERANCIA_LPA:
                    indicadores.lucro_por_acao = None

        return indicadores

    def obter_historico(self, ticker: str, periodo: str = "1mo") -> List[Dict[str, Any]]:
        """Retorna histórico de preços e volume."""
        s_ticker = sanitizar_ticker(ticker)
        return self.yfinance.buscar_historico(s_ticker, periodo=periodo)

    def detectar_anomalias(self, ticker: str) -> ResultadoAnomalia:
        """Calcula anomalias estatísticas básicas de preço e múltiplos."""
        s_ticker = sanitizar_ticker(ticker)
        cotacao = self.obter_cotacao(s_ticker)
        indicadores = self.obter_indicadores(s_ticker)

        anomalias = []
        severidade = "baixa"

        # Variação diária extrema (> 5% ou < -5%)
        if cotacao.variacao_dia_pct is not None and abs(cotacao.variacao_dia_pct) >= 5.0:
            anomalias.append(f"Variação intradiária atípica de {cotacao.variacao_dia_pct:.2f}%")
            severidade = "media" if abs(cotacao.variacao_dia_pct) < 10.0 else "alta"

        # P/L negativo (prejuízo contábil)
        if indicadores.preco_sobre_lucro is not None and indicadores.preco_sobre_lucro < 0:
            anomalias.append(f"P/L negativo ({indicadores.preco_sobre_lucro:.1f}), indicando prejuízo contábil")
            severidade = "alta"

        # ROE excessivamente baixo/negativo
        if indicadores.roe_pct is not None and indicadores.roe_pct < 0:
            anomalias.append(f"ROE negativo ({indicadores.roe_pct:.1f}%)")
            if severidade == "baixa":
                severidade = "media"

        possui = len(anomalias) > 0
        desc = "; ".join(anomalias) if possui else "Nenhuma anomalia crítica identificada nos parâmetros avaliados."

        return ResultadoAnomalia(
            ticker=s_ticker,
            possui_anomalia=possui,
            descricao=desc,
            severidade=severidade,
            metricas_avaliadas=["variacao_dia_pct", "preco_sobre_lucro", "roe_pct"],
        )
