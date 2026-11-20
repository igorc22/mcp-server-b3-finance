import json
import sys
import types
from typing import ClassVar

import pytest

from mcp_server_b3.clients.news_client import NewsClient
from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.logs import configurar_logs


class ReadTimeout(Exception):
    """Imita o timeout da biblioteca HTTP usada pela Tavily."""


class FakeTavily:
    """Substitui TavilyClient; registra chamadas e levanta ou devolve o que for configurado."""

    chamadas: ClassVar[list] = []
    erro = None
    resposta = None

    def __init__(self, api_key):
        self.api_key = api_key

    def search(self, **kwargs):
        FakeTavily.chamadas.append(kwargs)
        if FakeTavily.erro is not None:
            raise FakeTavily.erro
        return FakeTavily.resposta


class FakeNewsApi:
    """Substitui NewsApiClient; registra chamadas e levanta ou devolve o que for configurado."""

    chamadas: ClassVar[list] = []
    erro = None
    resposta = None

    def __init__(self, api_key):
        self.api_key = api_key

    def get_everything(self, **kwargs):
        FakeNewsApi.chamadas.append(kwargs)
        if FakeNewsApi.erro is not None:
            raise FakeNewsApi.erro
        return FakeNewsApi.resposta


@pytest.fixture(autouse=True)
def modulos_falsos(monkeypatch):
    """Instala os módulos tavily e newsapi falsos e limpa o ambiente de chaves."""
    FakeTavily.chamadas, FakeTavily.erro, FakeTavily.resposta = [], None, None
    FakeNewsApi.chamadas, FakeNewsApi.erro, FakeNewsApi.resposta = [], None, None
    tavily = types.ModuleType("tavily")
    tavily.TavilyClient = FakeTavily
    newsapi = types.ModuleType("newsapi")
    newsapi.NewsApiClient = FakeNewsApi
    monkeypatch.setitem(sys.modules, "tavily", tavily)
    monkeypatch.setitem(sys.modules, "newsapi", newsapi)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("NEWS_API_KEY", raising=False)


def _cliente(tavily=True, newsapi=True):
    return NewsClient(
        tavily_api_key="tvly-fake" if tavily else None,
        newsapi_key="newsapi-fake" if newsapi else None,
    )


def _resposta_tavily(*titulos):
    return {"results": [
        {"title": t, "content": "resumo", "url": f"https://ex.com/{i}", "published_date": "2026-11-12"}
        for i, t in enumerate(titulos)
    ]}


def _resposta_newsapi(*titulos):
    return {"articles": [
        {"title": t, "description": "descrição", "url": f"https://ex.com/n{i}",
         "source": {"name": "Valor"}, "publishedAt": "2026-11-12T10:00:00Z"}
        for i, t in enumerate(titulos)
    ]}


def _linhas_json(texto):
    linhas = []
    for linha in texto.splitlines():
        if linha.startswith("{"):
            linhas.append(json.loads(linha))
    return linhas


def test_sem_chaves_levanta_erro_de_configuracao():
    with pytest.raises(FonteIndisponivelError) as info:
        NewsClient().buscar_noticias("petrobras")

    erro = info.value
    assert erro.causa == "sem_configuracao"
    assert erro.retryable is False
    assert "TAVILY_API_KEY" in str(erro)
    assert "TAVILY_API_KEY" in erro.detalhe
    assert FakeTavily.chamadas == [] and FakeNewsApi.chamadas == []


def test_sem_chaves_registra_uma_linha_de_erro(capsys):
    configurar_logs("INFO")

    with pytest.raises(FonteIndisponivelError):
        NewsClient().buscar_noticias("petrobras")

    linhas = _linhas_json(capsys.readouterr().err)
    assert len(linhas) == 1
    assert linhas[0]["nivel"] == "ERROR"
    assert linhas[0]["causa"] == "sem_configuracao"
    assert linhas[0]["operacao"] == "buscar_noticias"


def test_tavily_ok_nao_chama_newsapi():
    FakeTavily.resposta = _resposta_tavily("Petrobras sobe", "Ibovespa fecha em alta")

    resultados, falhas = _cliente().buscar_noticias("petrobras", limite=2)

    assert [r.titulo for r in resultados] == ["Petrobras sobe", "Ibovespa fecha em alta"]
    assert all(r.fonte == "Tavily" for r in resultados)
    assert FakeTavily.chamadas[0]["max_results"] == 2
    assert FakeNewsApi.chamadas == []
    assert falhas == []


def test_tavily_com_timeout_usa_newsapi_e_reporta_a_falha(capsys):
    configurar_logs()
    FakeTavily.erro = ReadTimeout("tempo esgotado")
    FakeNewsApi.resposta = _resposta_newsapi("Vale anuncia dividendos")

    resultados, falhas = _cliente().buscar_noticias("vale")

    assert [r.titulo for r in resultados] == ["Vale anuncia dividendos"]
    assert resultados[0].fonte == "Valor"
    assert len(falhas) == 1
    assert falhas[0].fonte == "Tavily"
    assert falhas[0].causa == "timeout"
    assert isinstance(falhas[0].__cause__, ReadTimeout)
    linhas = _linhas_json(capsys.readouterr().err)
    assert any(linha.get("fonte") == "Tavily" for linha in linhas)


def test_as_duas_fontes_falham_levanta_erro_agregado(capsys):
    configurar_logs()
    FakeTavily.erro = ReadTimeout("tempo esgotado")
    FakeNewsApi.erro = ReadTimeout("tempo esgotado")

    with pytest.raises(FonteIndisponivelError) as info:
        _cliente().buscar_noticias("vale")

    erro = info.value
    assert "Tavily" in erro.fonte
    assert "NewsAPI" in erro.fonte
    assert erro.retryable is True
    assert isinstance(erro.__cause__, FonteIndisponivelError)
    assert isinstance(erro.__cause__.__cause__, ReadTimeout)


def test_as_duas_vazias_devolve_lista_vazia():
    FakeTavily.resposta = _resposta_tavily()
    FakeNewsApi.resposta = _resposta_newsapi()

    assert _cliente().buscar_noticias("vale") == ([], [])


def test_tavily_falha_e_newsapi_vazia_devolve_lista_vazia_com_a_falha():
    FakeTavily.erro = ReadTimeout("tempo esgotado")
    FakeNewsApi.resposta = _resposta_newsapi()

    noticias, falhas = _cliente().buscar_noticias("vale")

    assert noticias == []
    assert [f.fonte for f in falhas] == ["Tavily"]


def test_tavily_vazia_e_newsapi_falha_devolve_lista_vazia_com_a_falha():
    FakeTavily.resposta = _resposta_tavily()
    FakeNewsApi.erro = ReadTimeout("tempo esgotado")

    noticias, falhas = _cliente().buscar_noticias("vale")

    assert noticias == []
    assert [f.fonte for f in falhas] == ["NewsAPI"]
