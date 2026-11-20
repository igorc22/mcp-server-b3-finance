
from mcp_server_b3.clients.news_client import NewsClient
from mcp_server_b3.core.exceptions import ParametroInvalidoError
from mcp_server_b3.core.formatting import sanitizar_ticker
from mcp_server_b3.core.models import Aviso, NoticiaFinanceira

LIMITE_MIN_NOTICIAS = 1
LIMITE_MAX_NOTICIAS = 20


def _validar_limite(limite: int) -> None:
    if not LIMITE_MIN_NOTICIAS <= limite <= LIMITE_MAX_NOTICIAS:
        raise ParametroInvalidoError("limite", f"use um número de {LIMITE_MIN_NOTICIAS} a {LIMITE_MAX_NOTICIAS}")


class NewsService:
    """Busca de notícias por ticker ou por assunto."""

    def __init__(self, news_client: NewsClient | None = None):
        self.client = news_client or NewsClient()

    def buscar_por_ticker(self, ticker: str, limite: int = 5) -> tuple[list[NoticiaFinanceira], list[Aviso]]:
        """Notícias recentes sobre a ação (a busca é "Ações TICKER"). Devolve as notícias e um aviso por fonte que falhou."""
        s_ticker = sanitizar_ticker(ticker)
        if not s_ticker:
            raise ParametroInvalidoError("ticker", "informe um código como PETR4")
        _validar_limite(limite)
        return self._buscar(f"Ações {s_ticker}", limite)

    def buscar_por_tema(self, tema: str, limite: int = 5) -> tuple[list[NoticiaFinanceira], list[Aviso]]:
        """Notícias por assunto, como 'commodities' ou 'selic'. Devolve as notícias e um aviso por fonte que falhou."""
        s_tema = (tema or "").strip()
        if not s_tema:
            raise ParametroInvalidoError("tema", "informe um assunto, como 'selic' ou 'commodities'")
        _validar_limite(limite)
        return self._buscar(s_tema, limite)

    def _buscar(self, consulta: str, limite: int) -> tuple[list[NoticiaFinanceira], list[Aviso]]:
        noticias, falhas = self.client.buscar_noticias(consulta, limite=limite)
        return noticias, [Aviso.de_erro(falha) for falha in falhas]
