import logging
from types import SimpleNamespace

import brapi
import httpx
import pytest

from mcp_server_b3.clients import brapi_client
from mcp_server_b3.clients.brapi_client import BrapiClient
from mcp_server_b3.core.exceptions import (
    FonteIndisponivelError,
    TickerNaoEncontradoError,
)
from mcp_server_b3.core.models import Cotacao


class ErroHttp(Exception):
    """Imita o erro da SDK da Brapi, que traz o código HTTP."""

    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class FakeQuote:
    """Substitui client.quote; registra chamadas e levanta ou devolve o que for configurado."""

    def __init__(self, erro=None, resposta=None):
        self.erro = erro
        self.resposta = resposta
        self.chamadas = 0

    def retrieve(self, tickers):
        self.chamadas += 1
        if self.erro is not None:
            raise self.erro
        return self.resposta


def _cliente_com_fake(api_key="token-fake", erro=None, resposta=None):
    cliente = BrapiClient(api_key=api_key)
    fake = SimpleNamespace(quote=FakeQuote(erro=erro, resposta=resposta))
    cliente._client = fake
    return cliente, fake.quote


def _limpar_env_brapi(monkeypatch):
    monkeypatch.delenv("BRAPI_TOKEN", raising=False)
    monkeypatch.delenv("BRAPI_API_KEY", raising=False)


def test_404_real_da_sdk_devolve_none(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    resposta = httpx.Response(404, request=httpx.Request("GET", "https://brapi.dev/api/quote/XYZW3"))
    erro = brapi.NotFoundError("não encontrado", response=resposta, body=None)
    cliente, _ = _cliente_com_fake(erro=erro)

    assert cliente.buscar_cotacao("XYZW3") is None


def test_500_vira_fonte_indisponivel_retryable(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    cliente, _ = _cliente_com_fake(erro=ErroHttp(500))

    with pytest.raises(FonteIndisponivelError) as info:
        cliente.buscar_cotacao("PETR4")

    assert info.value.retryable is True
    assert info.value.causa == "http_5xx"
    assert info.value.fonte == "Brapi"


def test_401_vira_fonte_indisponivel_sem_retry(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    cliente, _ = _cliente_com_fake(erro=ErroHttp(401))

    with pytest.raises(FonteIndisponivelError) as info:
        cliente.buscar_cotacao("PETR4")

    assert info.value.retryable is False
    assert info.value.causa == "autenticacao"


def test_sem_token_devolve_none_sem_chamar_api(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    cliente, quote = _cliente_com_fake(api_key=None, resposta=SimpleNamespace(results=[]))

    assert cliente.buscar_cotacao("PETR4") is None
    assert quote.chamadas == 0


def test_sem_token_registra_evento_debug(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    eventos = []
    monkeypatch.setattr(
        brapi_client,
        "registrar_evento",
        lambda nivel, evento, **campos: eventos.append((nivel, evento, campos)),
    )

    assert BrapiClient(api_key="").buscar_cotacao("PETR4") is None

    assert eventos == [(logging.DEBUG, "brapi_sem_token", {})]


def test_resposta_valida_vira_cotacao(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    resultado = SimpleNamespace(
        long_name="Petrobras PN",
        short_name="PETR4",
        regular_market_price=38.5,
        regular_market_change_percent=1.2,
        fifty_two_week_low=30.0,
        fifty_two_week_high=45.0,
        regular_market_volume=1000000.0,
    )
    cliente, _ = _cliente_com_fake(resposta=SimpleNamespace(results=[resultado]))

    cotacao = cliente.buscar_cotacao("PETR4")

    assert isinstance(cotacao, Cotacao)
    assert cotacao.fonte == "Brapi"
    assert cotacao.ticker == "PETR4"
    assert cotacao.preco_atual == 38.5
    assert cotacao.nome_empresa == "Petrobras PN"


def test_preco_ausente_devolve_none(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    resultado = SimpleNamespace(regular_market_price=None)
    cliente, _ = _cliente_com_fake(resposta=SimpleNamespace(results=[resultado]))

    assert cliente.buscar_cotacao("PETR4") is None


def test_token_so_com_espacos_conta_como_sem_token(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    cliente, quote = _cliente_com_fake(api_key="   ", resposta=SimpleNamespace(results=[]))

    assert cliente.buscar_cotacao("PETR4") is None
    assert quote.chamadas == 0


class FakeQuoteCompleto:
    """Substitui client.quote para perfil e pares: retrieve (com modules) e list (busca e setor)."""

    def __init__(self, resultado=None, erro_retrieve=None, papeis_busca=(), papeis_setor=(), erro_list=None):
        self.resultado = resultado
        self.erro_retrieve = erro_retrieve
        self.papeis_busca = list(papeis_busca)
        self.papeis_setor = list(papeis_setor)
        self.erro_list = erro_list
        self.chamadas_list = []

    def retrieve(self, tickers, modules=None):
        if self.erro_retrieve is not None:
            raise self.erro_retrieve
        return self.resultado

    def list(self, **kwargs):
        self.chamadas_list.append(kwargs)
        if self.erro_list is not None:
            raise self.erro_list
        if "search" in kwargs:
            return SimpleNamespace(stocks=self.papeis_busca, total_pages=1)
        return SimpleNamespace(stocks=self.papeis_setor, total_pages=1)


def _cliente_perfil(quote):
    cliente = BrapiClient(api_key="token-fake")
    cliente._client = SimpleNamespace(quote=quote)
    return cliente


def _resposta_perfil(sector="Bens Industriais", industry="Máquinas e Equipamentos", sumario="Fabrica motores."):
    perfil = SimpleNamespace(sector=sector, industry=industry, long_business_summary=sumario)
    resultado = SimpleNamespace(
        long_name="WEG S.A.", market_cap=180000000000.0, summary_profile=perfil
    )
    return SimpleNamespace(results=[resultado])


def test_buscar_perfil_traz_setor_subsetor_e_sumario(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    cliente = _cliente_perfil(FakeQuoteCompleto(resultado=_resposta_perfil()))

    perfil = cliente.buscar_perfil("WEGE3")

    assert perfil.ticker == "WEGE3"
    assert perfil.nome == "WEG S.A."
    assert perfil.setor == "Bens Industriais"
    assert perfil.subsetor == "Máquinas e Equipamentos"
    assert perfil.sumario == "Fabrica motores."
    assert perfil.valor_mercado == 180000000000.0
    assert perfil.pares is None
    assert perfil.fonte == "Brapi"


def test_buscar_perfil_sem_summary_profile_deixa_campos_none(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    resultado = SimpleNamespace(long_name="WEG S.A.", market_cap=None, summary_profile=None)
    cliente = _cliente_perfil(FakeQuoteCompleto(resultado=SimpleNamespace(results=[resultado])))

    perfil = cliente.buscar_perfil("WEGE3")

    assert perfil.nome == "WEG S.A."
    assert perfil.setor is None
    assert perfil.subsetor is None
    assert perfil.sumario is None


def test_buscar_perfil_levanta_ticker_nao_encontrado_no_404_com_sugestao(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    resposta = httpx.Response(404, request=httpx.Request("GET", "https://brapi.dev/api/quote/WEGE4"))
    erro = brapi.NotFoundError("não encontrado", response=resposta, body=None)
    papeis = [SimpleNamespace(stock="WEGE3", name="WEG S.A.", sector="Bens Industriais", market_cap=1.0)]
    cliente = _cliente_perfil(FakeQuoteCompleto(erro_retrieve=erro, papeis_busca=papeis))

    with pytest.raises(TickerNaoEncontradoError) as info:
        cliente.buscar_perfil("WEGE4")

    assert "não encontrado" in str(info.value)
    assert "Você quis dizer WEGE3" in str(info.value)


def test_buscar_perfil_404_sem_sugestao_mantem_a_mensagem_padrao(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    resposta = httpx.Response(404, request=httpx.Request("GET", "https://brapi.dev/api/quote/XYZW3"))
    erro = brapi.NotFoundError("não encontrado", response=resposta, body=None)
    cliente = _cliente_perfil(FakeQuoteCompleto(erro_retrieve=erro, papeis_busca=[]))

    with pytest.raises(TickerNaoEncontradoError) as info:
        cliente.buscar_perfil("XYZW3")

    assert "não encontrado" in str(info.value)
    assert "Você quis dizer" not in str(info.value)


def test_buscar_perfil_sem_token_levanta_fonte_indisponivel_sem_configuracao(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    quote = FakeQuoteCompleto(resultado=_resposta_perfil())
    cliente = BrapiClient(api_key="")
    cliente._client = SimpleNamespace(quote=quote)

    with pytest.raises(FonteIndisponivelError) as info:
        cliente.buscar_perfil("WEGE3")

    assert info.value.causa == "sem_configuracao"
    assert info.value.retryable is False
    assert info.value.detalhe == "defina BRAPI_TOKEN no .env"


def test_buscar_pares_ordena_por_valor_de_mercado_e_remove_fracionarios(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    busca = [SimpleNamespace(stock="TUPY3", name="Tupy S.A.", sector="Bens Industriais", market_cap=40.0)]
    setor = [
        SimpleNamespace(stock="WEGE3F", name="WEG S.A.", sector="Bens Industriais", market_cap=90.0),
        SimpleNamespace(stock="WEGE3", name="WEG S.A.", sector="Bens Industriais", market_cap=80.0),
        SimpleNamespace(stock="WEGE4", name="WEG S.A.", sector="Bens Industriais", market_cap=70.0),
        SimpleNamespace(stock="TUPY3", name="Tupy S.A.", sector="Bens Industriais", market_cap=40.0),
        SimpleNamespace(stock="ROMI3", name="Indústrias Romi", sector="Bens Industriais", market_cap=20.0),
    ]
    cliente = _cliente_perfil(FakeQuoteCompleto(papeis_busca=busca, papeis_setor=setor))

    pares = cliente.buscar_pares("TUPY3", limite=5)

    assert pares.setor == "Bens Industriais"
    assert pares.total == 3
    assert pares.posicao == 2
    assert [p.ticker for p in pares.pares] == ["WEGE3", "TUPY3", "ROMI3"]
    assert pares.pares[0].valor_mercado == 80.0


def test_buscar_pares_devolve_none_quando_setor_nao_esta_na_lista(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    cliente = _cliente_perfil(FakeQuoteCompleto(papeis_busca=[], papeis_setor=[]))

    assert cliente.buscar_pares("WEGE3") is None


def test_buscar_pares_sem_token_levanta_fonte_indisponivel(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    cliente = BrapiClient(api_key="")
    cliente._client = SimpleNamespace(quote=FakeQuoteCompleto())

    with pytest.raises(FonteIndisponivelError) as info:
        cliente.buscar_pares("WEGE3")

    assert info.value.causa == "sem_configuracao"


def test_404_com_busca_de_sugestao_falhando_ainda_levanta_ticker_nao_encontrado(monkeypatch):
    _limpar_env_brapi(monkeypatch)
    resposta = httpx.Response(404, request=httpx.Request("GET", "https://brapi.dev/api/quote/WEGE4"))
    erro = brapi.NotFoundError("não encontrado", response=resposta, body=None)
    cliente = _cliente_perfil(FakeQuoteCompleto(erro_retrieve=erro, erro_list=ErroHttp(500)))

    with pytest.raises(TickerNaoEncontradoError) as info:
        cliente.buscar_perfil("WEGE4")

    assert "não encontrado" in str(info.value)
    assert "Você quis dizer" not in str(info.value)
