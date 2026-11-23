import logging
import os
import re

import brapi

from mcp_server_b3.clients.erros import e_nao_encontrado, falha_de_fonte
from mcp_server_b3.core.exceptions import (
    FonteIndisponivelError,
    TickerNaoEncontradoError,
)
from mcp_server_b3.core.logs import registrar_erro, registrar_evento
from mcp_server_b3.core.models import Cotacao, ParDoSetor, ParesDoSetor, PerfilEmpresa

MAX_PAGINAS_SETOR = 3
ITENS_POR_PAGINA = 100


def eh_papel_inteiro(codigo: str) -> bool:
    """True para o código de um papel inteiro (WEGE3, TAEE11); False para o fracionário (WEGE3F)."""
    return re.fullmatch(r"[A-Z]{4}[0-9]{1,2}", codigo or "") is not None


def _sem_token(operacao: str, ticker: str) -> FonteIndisponivelError:
    """Erro de configuração, registrado como ERROR porque pede ação de quem opera o servidor."""
    erro = FonteIndisponivelError(
        "Brapi", causa="sem_configuracao", retryable=False, detalhe="defina BRAPI_TOKEN no .env"
    )
    registrar_erro(erro, operacao=operacao, ticker=ticker)
    return erro


class BrapiClient:
    """Cotação e perfil pela Brapi. Sem token, a cotação devolve None e o serviço cai no yfinance; o perfil levanta erro."""

    def __init__(self, api_key: str | None = None, timeout: int = 10):
        chave = api_key or os.getenv("BRAPI_TOKEN") or os.getenv("BRAPI_API_KEY") or ""
        self.api_key = chave.strip() or None
        self.timeout = timeout
        self._client: brapi.Brapi | None = None

    def _get_client(self) -> brapi.Brapi | None:
        if not self.api_key:
            return None
        if self._client is None:
            self._client = brapi.Brapi(api_key=self.api_key, timeout=self.timeout, max_retries=1)
        return self._client

    def buscar_cotacao(self, ticker: str) -> Cotacao | None:
        """Preço, variação do dia, faixa de 52 semanas e volume. None se faltar token, ticker ou preço."""
        client = self._get_client()
        if not client:
            registrar_evento(logging.DEBUG, "brapi_sem_token")
            return None
        try:
            resp = client.quote.retrieve(tickers=ticker)
            if not resp or not resp.results:
                return None
            res = resp.results[0]
            preco = getattr(res, "regular_market_price", None)
            if preco is None:
                return None
            return Cotacao(
                ticker=ticker,
                nome_empresa=getattr(res, "long_name", None) or getattr(res, "short_name", None),
                preco_atual=float(preco),
                variacao_dia_pct=getattr(res, "regular_market_change_percent", None),
                minima_52s=getattr(res, "fifty_two_week_low", None),
                maxima_52s=getattr(res, "fifty_two_week_high", None),
                volume_dia=getattr(res, "regular_market_volume", None),
                fonte="Brapi",
            )
        except Exception as exc:
            if e_nao_encontrado(exc):
                return None
            raise falha_de_fonte("Brapi", "buscar_cotacao", exc, ticker=ticker) from exc

    def _cliente_ou_erro(self, operacao: str, ticker: str) -> brapi.Brapi:
        """Cliente da Brapi; sem token, levanta sem_configuracao (perfil e pares não têm reserva)."""
        client = self._get_client()
        if client is None:
            raise _sem_token(operacao, ticker)
        return client

    def buscar_perfil(self, ticker: str) -> PerfilEmpresa | None:
        """Nome, setor, subsetor, valor de mercado e sumário (summaryProfile). Pares ficam para buscar_pares.

        404 vira TickerNaoEncontradoError, com a sugestão de um papel parecido quando há. None só se a Brapi não trouxer resultado.
        """
        client = self._cliente_ou_erro("buscar_perfil", ticker)
        try:
            resposta = client.quote.retrieve(tickers=ticker, modules="summaryProfile")
        except Exception as exc:
            if e_nao_encontrado(exc):
                # o raise fica dentro do except, e um except não captura o que a própria cláusula levanta:
                # a TickerNaoEncontradoError sai direto daqui, sem passar pelo falha_de_fonte logo abaixo
                raise self._ticker_nao_encontrado(ticker) from exc
            raise falha_de_fonte("Brapi", "buscar_perfil", exc, ticker=ticker) from exc

        if not resposta or not resposta.results:
            return None
        resultado = resposta.results[0]
        cadastro = getattr(resultado, "summary_profile", None)
        return PerfilEmpresa(
            ticker=ticker,
            nome=getattr(resultado, "long_name", None),
            setor=getattr(cadastro, "sector", None),
            subsetor=getattr(cadastro, "industry", None),
            valor_mercado=getattr(resultado, "market_cap", None),
            sumario=getattr(cadastro, "long_business_summary", None),
            fonte="Brapi",
        )

    def _ticker_nao_encontrado(self, ticker: str) -> TickerNaoEncontradoError:
        """Erro do 404. A sugestão é ajuda: se a busca falhar, o 404 segue valendo sem ela."""
        try:
            sugestao = self.sugerir_ticker(ticker)
        except FonteIndisponivelError:
            sugestao = None
        if not sugestao:
            return TickerNaoEncontradoError(ticker)
        return TickerNaoEncontradoError(
            ticker, mensagem=f"Ticker '{ticker}' não encontrado. Você quis dizer {sugestao}?"
        )

    def sugerir_ticker(self, ticker: str) -> str | None:
        """Um papel inteiro com as mesmas 4 letras, diferente do digitado (WEGE4 vira WEGE3). None se não houver."""
        client = self._cliente_ou_erro("sugerir_ticker", ticker)
        try:
            resposta = client.quote.list(search=ticker[:4])
        except Exception as exc:
            raise falha_de_fonte("Brapi", "sugerir_ticker", exc, ticker=ticker) from exc
        for item in resposta.stocks:
            if eh_papel_inteiro(item.stock) and item.stock != ticker:
                return item.stock
        return None

    def buscar_pares(self, ticker: str, limite: int = 5) -> ParesDoSetor | None:
        """Os maiores do setor por valor de mercado e a posição da empresa. None se o setor não estiver na lista.

        Fica um papel por empresa (o primeiro da lista, que já vem ordenada) e só papéis inteiros.
        """
        client = self._cliente_ou_erro("buscar_pares", ticker)
        try:
            busca = client.quote.list(search=ticker)
            proprio = next((item for item in busca.stocks if item.stock == ticker), None)
            setor = proprio.sector if proprio else None
            if not setor:
                return None

            papeis = []
            pagina, total_paginas = 1, 1
            while pagina <= min(total_paginas, MAX_PAGINAS_SETOR):
                resposta = client.quote.list(
                    sector=setor,
                    sort_by="market_cap_basic",
                    sort_order="desc",
                    type="stock",
                    limit=str(ITENS_POR_PAGINA),
                    page=str(pagina),
                )
                papeis.extend(resposta.stocks)
                total_paginas = int(resposta.total_pages or 1)
                pagina += 1
        except Exception as exc:
            raise falha_de_fonte("Brapi", "buscar_pares", exc, ticker=ticker) from exc

        lista: list[ParDoSetor] = []
        empresas: set[str] = set()
        for item in papeis:
            if not eh_papel_inteiro(item.stock) or item.name in empresas:
                continue
            empresas.add(item.name)
            lista.append(ParDoSetor(ticker=item.stock, nome=item.name, valor_mercado=item.market_cap))
        if not lista:
            return None

        # também pelo nome: na SHUL3, o papel que ficou na lista pode ser o SHUL4, da mesma empresa
        posicao = next(
            (i for i, par in enumerate(lista, start=1) if par.ticker == ticker or par.nome == proprio.name),
            None,
        )
        return ParesDoSetor(setor=setor, posicao=posicao, total=len(lista), pares=lista[:limite])
