from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_server_b3.services.news_service import NewsService


def register_news_tools(mcp: FastMCP, service: NewsService) -> None:
    """Registra a tool de busca de notícias."""

    @mcp.tool()
    def search_financial_news(query: str, limite: int = 5) -> dict[str, Any]:
        """Notícias recentes de mercado sobre um ticker ou tema, com título, resumo, link e fonte.

        A resposta traz `dados` (notícias) e `avisos` (fontes que falharam, com o motivo em `causa`).
        """
        noticias, avisos = service.buscar_por_tema(query, limite=limite)
        return {
            "dados": [n.model_dump() for n in noticias],
            "avisos": [a.model_dump() for a in avisos],
        }
