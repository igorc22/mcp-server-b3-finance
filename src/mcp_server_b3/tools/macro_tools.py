from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_server_b3.services.macro_service import MacroService


def register_macro_tools(mcp: FastMCP, service: MacroService) -> None:
    """Registra a tool de indicadores do Banco Central."""

    @mcp.tool()
    def get_economic_indicators(indicador: str | None = None) -> dict[str, Any]:
        """Taxas oficiais do Banco Central: SELIC, CDI, IPCA 12m e dólar PTAX.

        Se `indicador` não for informado, retorna todos os principais (SELIC, CDI, IPCA_12M, DOLAR_PTAX).
        Caso queira apenas um, passe o nome: 'SELIC', 'CDI', 'IPCA_12M' ou 'DOLAR_PTAX'.
        A resposta traz `dados` (indicadores que responderam) e `avisos` (séries que falharam, com o nome da série em `detalhe`).
        """
        if indicador:
            ind = service.obter_indicador(indicador)
            return {"dados": [ind.model_dump()], "avisos": []}
        indicadores, avisos = service.obter_taxas_principais()
        return {
            "dados": [i.model_dump() for i in indicadores],
            "avisos": [a.model_dump() for a in avisos],
        }
