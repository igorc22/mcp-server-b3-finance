import os

from mcp_server_b3.clients.erros import agregar_falhas, falha_de_fonte
from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.logs import registrar_erro
from mcp_server_b3.core.models import NoticiaFinanceira

FONTE_NOTICIAS = "Notícias (Tavily/NewsAPI)"


class NewsClient:
    """Notícias pela Tavily; se não vier nada, tenta a NewsAPI. Sem nenhuma chave, levanta erro de configuração."""

    def __init__(self, tavily_api_key: str | None = None, newsapi_key: str | None = None):
        chave_tavily = tavily_api_key or os.getenv("TAVILY_API_KEY") or ""
        chave_newsapi = newsapi_key or os.getenv("NEWS_API_KEY") or ""
        self.tavily_key = chave_tavily.strip() or None
        self.newsapi_key = chave_newsapi.strip() or None

    def buscar_noticias(self, query: str, limite: int = 5) -> tuple[list[NoticiaFinanceira], list[FonteIndisponivelError]]:
        """Até `limite` notícias, da primeira fonte que trouxer resultado, e as falhas de fontes que caíram no caminho. Levanta erro se nenhuma fonte responder."""
        if not self.tavily_key and not self.newsapi_key:
            erro = FonteIndisponivelError(
                FONTE_NOTICIAS,
                causa="sem_configuracao",
                retryable=False,
                detalhe="defina TAVILY_API_KEY ou NEWS_API_KEY no .env",
            )
            registrar_erro(erro, operacao="buscar_noticias")
            raise erro

        falhas = []
        respondeu = False

        if self.tavily_key:
            try:
                resultados = self._buscar_tavily(query, limite)
            except Exception as exc:  # noqa: BLE001
                falhas.append(self._falha("Tavily", exc, query))
            else:
                respondeu = True
                if resultados:
                    return resultados, falhas

        if self.newsapi_key:
            try:
                resultados = self._buscar_newsapi(query, limite)
            except Exception as exc:  # noqa: BLE001
                falhas.append(self._falha("NewsAPI", exc, query))
            else:
                respondeu = True
                if resultados:
                    return resultados, falhas

        if respondeu:
            return [], falhas
        raise agregar_falhas(falhas) from falhas[0]

    @staticmethod
    def _falha(fonte: str, exc: Exception, query: str) -> FonteIndisponivelError:
        """Falha da fonte com a exceção original como causa, para o log e para quem ler a cadeia."""
        falha = falha_de_fonte(fonte, "buscar_noticias", exc, query=query)
        falha.__cause__ = exc
        return falha

    def _buscar_tavily(self, query: str, limite: int) -> list[NoticiaFinanceira]:
        from tavily import TavilyClient
        client = TavilyClient(api_key=self.tavily_key)
        response = client.search(
            query=f"{query} mercado financeiro B3",
            search_depth="basic",
            max_results=limite,
        )
        return [
            NoticiaFinanceira(
                titulo=item.get("title", ""),
                resumo=item.get("content", ""),
                url=item.get("url", ""),
                fonte="Tavily",
                publicado_em=item.get("published_date"),
            )
            for item in response.get("results", [])
        ]

    def _buscar_newsapi(self, query: str, limite: int) -> list[NoticiaFinanceira]:
        from newsapi import NewsApiClient
        newsapi = NewsApiClient(api_key=self.newsapi_key)
        response = newsapi.get_everything(
            q=query,
            language="pt",
            sort_by="relevancy",
            page_size=limite,
        )
        return [
            NoticiaFinanceira(
                titulo=art.get("title", ""),
                resumo=art.get("description", ""),
                url=art.get("url", ""),
                fonte=art.get("source", {}).get("name", "NewsAPI"),
                publicado_em=art.get("publishedAt"),
            )
            for art in response.get("articles", [])
        ]
