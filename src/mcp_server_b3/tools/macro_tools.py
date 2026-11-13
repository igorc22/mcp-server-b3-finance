from typing import Any, Dict, List, Optional
from mcp.server.fastmcp import FastMCP
from mcp_server_b3.services.macro_service import MacroService


def register_macro_tools(mcp: FastMCP, service: MacroService) -> None:
    """Registra ferramentas de dados macroeconômicos no servidor MCP."""

    @mcp.tool()
    def get_economic_indicators(indicador: Optional[str] = None) -> List[Dict[str, Any]]:
        """Consulta as taxas econômicas oficiais do Banco Central do Brasil.

        Se `indicador` não for informado, retorna todos os principais (SELIC, CDI, IPCA_12M, DOLAR_PTAX).
        Caso queira apenas um, passe o nome: 'SELIC', 'CDI', 'IPCA_12M' ou 'DOLAR_PTAX'.
        """
        if indicador:
            ind = service.obter_indicador(indicador)
            return [ind.model_dump()] if ind else []
        return [i.model_dump() for i in service.obter_taxas_principais()]
