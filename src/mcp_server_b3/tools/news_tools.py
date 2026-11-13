from typing import Any, Dict, List
from mcp.server.fastmcp import FastMCP
from mcp_server_b3.services.news_service import NewsService


def register_news_tools(mcp: FastMCP, service: NewsService) -> None:
    """Registra ferramentas de busca de notícias financeiras no servidor MCP."""

    @mcp.tool()
    def search_financial_news(query: str, limite: int = 5) -> List[Dict[str, Any]]:
        """Busca notícias recentes de mercado, fatos relevantes e análises sobre um ticker ou tema."""
        noticias = service.buscar_por_tema(query, limite=limite)
        return [n.model_dump() for n in noticias]
