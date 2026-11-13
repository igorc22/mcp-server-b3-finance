from typing import Any, Dict, List
from mcp.server.fastmcp import FastMCP
from mcp_server_b3.services.market_service import MarketService


def register_market_tools(mcp: FastMCP, service: MarketService) -> None:
    """Registra as ferramentas de mercado acionário no servidor MCP."""

    @mcp.tool()
    def get_stock_quote(ticker: str) -> Dict[str, Any]:
        """Obtém a cotação atualizada de uma ação da B3 (ex: PETR4, VALE3, ITUB4).

        Retorna preço atual em R$, variação percentual do dia, faixa de 52 semanas e volume.
        """
        cotacao = service.obter_cotacao(ticker)
        return cotacao.model_dump()

    @mcp.tool()
    def get_fundamental_data(ticker: str) -> Dict[str, Any]:
        """Obtém múltiplos e métricas fundamentalistas de valuation da empresa (P/L, P/VP, ROE, DY, LPA, EV/EBITDA)."""
        indicadores = service.obter_indicadores(ticker)
        return indicadores.model_dump()

    @mcp.tool()
    def get_historical_prices(ticker: str, periodo: str = "1mo") -> List[Dict[str, Any]]:
        """Obtém o histórico de preços diários e volume negociado.

        Períodos aceitos: 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y.
        """
        return service.obter_historico(ticker, periodo=periodo)

    @mcp.tool()
    def detect_stock_anomalies(ticker: str) -> Dict[str, Any]:
        """Detecta variações atípicas de preço intradiário, múltiplos distorcidos ou prejuízo operacional."""
        anomalia = service.detectar_anomalias(ticker)
        return anomalia.model_dump()
