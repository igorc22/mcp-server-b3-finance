import os
from typing import List, Optional
from mcp_server_b3.core.models import NoticiaFinanceira


class NewsClient:
    """Cliente para busca de notícias via Tavily ou NewsAPI com fallback gracioso."""

    def __init__(self, tavily_api_key: Optional[str] = None, newsapi_key: Optional[str] = None):
        self.tavily_key = tavily_api_key or os.getenv("TAVILY_API_KEY")
        self.newsapi_key = newsapi_key or os.getenv("NEWS_API_KEY")

    def buscar_noticias(self, query: str, limite: int = 5) -> List[NoticiaFinanceira]:
        """Busca notícias financeiras."""
        # Tenta Tavily primeiro
        if self.tavily_key:
            try:
                from tavily import TavilyClient
                client = TavilyClient(api_key=self.tavily_key)
                response = client.search(
                    query=f"{query} mercado financeiro B3",
                    search_depth="basic",
                    max_results=limite,
                )
                resultados = []
                for item in response.get("results", []):
                    resultados.append(NoticiaFinanceira(
                        titulo=item.get("title", ""),
                        resumo=item.get("content", ""),
                        url=item.get("url", ""),
                        fonte="Tavily",
                        publicado_em=item.get("published_date"),
                    ))
                if resultados:
                    return resultados
            except Exception:
                pass

        # Tenta NewsAPI
        if self.newsapi_key:
            try:
                from newsapi import NewsApiClient
                newsapi = NewsApiClient(api_key=self.newsapi_key)
                response = newsapi.get_everything(
                    q=query,
                    language="pt",
                    sort_by="relevancy",
                    page_size=limite,
                )
                artigos = response.get("articles", [])
                resultados = []
                for art in artigos:
                    resultados.append(NoticiaFinanceira(
                        titulo=art.get("title", ""),
                        resumo=art.get("description", ""),
                        url=art.get("url", ""),
                        fonte=art.get("source", {}).get("name", "NewsAPI"),
                        publicado_em=art.get("publishedAt"),
                    ))
                if resultados:
                    return resultados
            except Exception:
                pass

        return []
