import os
from urllib.parse import urlparse

from mcp_server_b3.clients.erros import falha_de_fonte
from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.logs import registrar_erro
from mcp_server_b3.core.models import ResultadoBusca, ResultadoWeb

FONTE_WEB = "Busca na web (Tavily)"
TAMANHO_TRECHO = 400
# Redes sociais ficam de fora: são legendas curtas e promocionais, sem o texto que uma análise precisa.
REDES_SOCIAIS = ["youtube.com", "instagram.com", "x.com", "twitter.com", "facebook.com", "tiktok.com"]


class WebClient:
    """Busca na web pela Tavily, com resposta curta e trechos das páginas. Sem a chave, levanta erro de configuração."""

    def __init__(self, tavily_api_key: str | None = None):
        chave = tavily_api_key or os.getenv("TAVILY_API_KEY") or ""
        self.tavily_key = chave.strip() or None

    def buscar(self, consulta: str, limite: int = 5) -> ResultadoBusca:
        """Até `limite` páginas do último ano, sem redes sociais. Levanta erro sem chave ou se a Tavily falhar."""
        if not self.tavily_key:
            erro = FonteIndisponivelError(
                FONTE_WEB,
                causa="sem_configuracao",
                retryable=False,
                detalhe="defina TAVILY_API_KEY no .env",
            )
            registrar_erro(erro, operacao="buscar_web")
            raise erro

        from tavily import TavilyClient

        try:
            client = TavilyClient(api_key=self.tavily_key)
            resposta = client.search(
                query=consulta,
                search_depth="basic",
                max_results=limite,
                time_range="year",
                exclude_domains=REDES_SOCIAIS,
                include_answer=True,
            )
        except Exception as exc:
            raise falha_de_fonte("Tavily", "buscar_web", exc, consulta=consulta) from exc

        return ResultadoBusca(
            resposta=resposta.get("answer") or None,
            resultados=[self._pagina(item) for item in resposta.get("results") or []],
        )

    @staticmethod
    def _pagina(item: dict) -> ResultadoWeb:
        """Uma página da Tavily: o domínio sai sem www e o trecho é cortado."""
        url = item.get("url") or ""
        dominio = (urlparse(url).hostname or "").removeprefix("www.")
        return ResultadoWeb(
            titulo=item.get("title") or "",
            trecho=(item.get("content") or "")[:TAMANHO_TRECHO],
            dominio=dominio,
            url=url,
        )
