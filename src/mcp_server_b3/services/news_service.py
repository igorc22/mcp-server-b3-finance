from typing import List, Optional
from mcp_server_b3.clients.news_client import NewsClient
from mcp_server_b3.core.formatting import sanitizar_ticker
from mcp_server_b3.core.models import NoticiaFinanceira


class NewsService:
    """Serviço para busca e filtro de notícias financeiras do mercado brasileiro."""

    def __init__(self, news_client: Optional[NewsClient] = None):
        self.client = news_client or NewsClient()

    def buscar_por_ticker(self, ticker: str, limite: int = 5) -> List[NoticiaFinanceira]:
        """Busca notícias recentes relacionadas ao ativo ou ticker."""
        s_ticker = sanitizar_ticker(ticker)
        return self.client.buscar_noticias(f"Ações {s_ticker}", limite=limite)

    def buscar_por_tema(self, tema: str, limite: int = 5) -> List[NoticiaFinanceira]:
        """Busca notícias por tópico macro ou setorial (ex: 'commodities', 'selic')."""
        return self.client.buscar_noticias(tema, limite=limite)
