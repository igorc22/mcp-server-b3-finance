import pytest

from mcp_server_b3.core.exceptions import FonteIndisponivelError, ParametroInvalidoError
from mcp_server_b3.core.models import Aviso
from mcp_server_b3.services.news_service import NewsService


class FakeNewsClient:
    def __init__(self, falhas=None):
        self.chamadas = []
        self.falhas = falhas or []

    def buscar_noticias(self, query, limite=5):
        self.chamadas.append((query, limite))
        return [], self.falhas


def _servico(falhas=None):
    client = FakeNewsClient(falhas)
    return NewsService(news_client=client), client


def test_falha_de_fonte_vira_aviso():
    falha = FonteIndisponivelError("Tavily", causa="timeout", retryable=True)
    servico, _ = _servico([falha])

    noticias, avisos = servico.buscar_por_tema("selic")

    assert noticias == []
    assert avisos == [Aviso(fonte="Tavily", causa="timeout", retryable=True, detalhe=None)]


def test_buscar_por_ticker_tambem_devolve_avisos():
    falha = FonteIndisponivelError("Tavily", causa="timeout", retryable=True)
    servico, client = _servico([falha])

    _, avisos = servico.buscar_por_ticker("petr4")

    assert client.chamadas == [("Ações PETR4", 5)]
    assert [a.fonte for a in avisos] == ["Tavily"]


@pytest.mark.parametrize("limite", [0, 21])
def test_limite_fora_da_faixa_e_parametro_invalido(limite):
    servico, client = _servico()
    with pytest.raises(ParametroInvalidoError) as info:
        servico.buscar_por_tema("selic", limite=limite)
    assert info.value.parametro == "limite"
    assert client.chamadas == []


@pytest.mark.parametrize("limite", [1, 20])
def test_limite_nos_extremos_e_aceito(limite):
    servico, client = _servico()
    servico.buscar_por_tema("selic", limite=limite)
    assert client.chamadas == [("selic", limite)]


@pytest.mark.parametrize("tema", ["", "  "])
def test_tema_vazio_e_parametro_invalido(tema):
    servico, client = _servico()
    with pytest.raises(ParametroInvalidoError) as info:
        servico.buscar_por_tema(tema)
    assert info.value.parametro == "tema"
    assert client.chamadas == []


def test_buscar_por_ticker_monta_a_busca_com_o_ticker_sanitizado():
    servico, client = _servico()
    servico.buscar_por_ticker("petr4")
    assert client.chamadas == [("Ações PETR4", 5)]


@pytest.mark.parametrize("ticker", ["", "..."])
def test_ticker_vazio_depois_de_sanitizar_e_parametro_invalido(ticker):
    servico, client = _servico()
    with pytest.raises(ParametroInvalidoError) as info:
        servico.buscar_por_ticker(ticker)
    assert info.value.parametro == "ticker"
    assert client.chamadas == []
