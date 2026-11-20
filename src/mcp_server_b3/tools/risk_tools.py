from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_server_b3.services.risco_service import RiscoService


def register_risk_tools(mcp: FastMCP, service: RiscoService) -> None:
    """Registra a tool de métricas de risco."""

    @mcp.tool()
    def get_risk_metrics(ticker: str) -> dict[str, Any]:
        """Risco e retorno de uma ação da B3 no último ano, comparado ao IBOV e à Selic (ex: PETR4).

        Traz Sharpe, Sortino, maior queda (max drawdown), VaR 95% diário (percentil 5 dos retornos históricos), beta e alpha anual pelo CAPM.
        Percentuais vêm em % (ex: `-35.2` é queda de 35,2%). Sem a Selic, Sharpe, Sortino e alpha vêm null e `avisos` explica o motivo; os outros campos saem normalmente.
        A resposta traz `dados` (métricas) e `avisos` (fontes que falharam).
        """
        metricas, avisos = service.obter_metricas(ticker)
        return {
            "dados": metricas.model_dump(),
            "avisos": [a.model_dump() for a in avisos],
        }
