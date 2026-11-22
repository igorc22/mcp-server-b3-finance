from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_server_b3.services.web_service import WebService


def register_web_tools(mcp: FastMCP, service: WebService) -> None:
    """Registra a tool de busca na web."""

    @mcp.tool()
    def search_web(consulta: str, limite: int = 5) -> dict[str, Any]:
        """Pesquisa aberta na web sobre uma empresa ou um fato do mercado, para perguntas que nenhuma outra tool responde.

        Use para perguntas como "por que o lucro da empresa caiu no 3T26?" ou "a empresa anunciou algum impairment?".
        Devolve `dados` com `resposta` (um resumo curto do provedor, ou null) e `resultados` (páginas com título, trecho,
        domínio e link). `limite` vai de 1 a 20. Não serve para cotação nem para indicadores: use as outras tools.
        A resposta traz `dados` e `avisos`, e `avisos` vem vazio porque a busca tem uma fonte só.
        """
        resultado, avisos = service.buscar(consulta, limite=limite)
        return {
            "dados": resultado.model_dump(),
            "avisos": [a.model_dump() for a in avisos],
        }
