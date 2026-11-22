import sys
import types
from typing import ClassVar

import pytest

from mcp_server_b3.clients.web_client import REDES_SOCIAIS, WebClient
from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.logs import configurar_logs


class ReadTimeout(Exception):
    """Imita o timeout da biblioteca HTTP usada pela Tavily."""


class FakeTavily:
    """Substitui TavilyClient; registra as chamadas e levanta ou devolve o que for configurado."""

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


@pytest.fixture(autouse=True)
def modulo_tavily_falso(monkeypatch):
    """Instala o módulo tavily falso e limpa a chave do ambiente, para o teste não depender do shell."""
    FakeTavily.chamadas, FakeTavily.erro, FakeTavily.resposta = [], None, None
    modulo = types.ModuleType("tavily")
    modulo.TavilyClient = FakeTavily
    monkeypatch.setitem(sys.modules, "tavily", modulo)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)


def _cliente(chave="tvly-fake"):
    return WebClient(tavily_api_key=chave)


def test_buscar_monta_resposta_e_resultados_com_dominio_sem_www():
    FakeTavily.resposta = {
        "answer": "O lucro caiu por causa do câmbio.",
        "results": [{"title": "Notícia", "content": "texto", "url": "https://www.valor.globo.com/x"}],
    }

    resultado = _cliente().buscar("lucro da WEG no 3T26")

    assert resultado.resposta == "O lucro caiu por causa do câmbio."
    assert len(resultado.resultados) == 1
    assert resultado.resultados[0].dominio == "valor.globo.com"
    assert resultado.resultados[0].url == "https://www.valor.globo.com/x"


def test_buscar_passa_a_consulta_crua_sem_sufixo():
    FakeTavily.resposta = {"results": []}

    _cliente().buscar("impairment da VALE3")

    assert FakeTavily.chamadas[0]["query"] == "impairment da VALE3"


def test_buscar_exclui_redes_sociais_e_limita_a_um_ano():
    FakeTavily.resposta = {"results": []}

    _cliente().buscar("selic", limite=3)

    chamada = FakeTavily.chamadas[0]
    assert chamada["time_range"] == "year"
    assert chamada["include_answer"] is True
    assert chamada["max_results"] == 3
    assert set(chamada["exclude_domains"]) == set(REDES_SOCIAIS)
    assert {"youtube.com", "instagram.com", "x.com", "twitter.com", "facebook.com", "tiktok.com"} <= set(REDES_SOCIAIS)


def test_trecho_e_cortado_em_400_caracteres():
    FakeTavily.resposta = {"results": [{"title": "t", "content": "a" * 900, "url": "https://ex.com/1"}]}

    resultado = _cliente().buscar("qualquer coisa")

    assert len(resultado.resultados[0].trecho) == 400


def test_resposta_vazia_da_tavily_vira_none_e_campos_ausentes_viram_texto_vazio():
    FakeTavily.resposta = {"answer": "", "results": [{"url": None}]}

    resultado = _cliente().buscar("qualquer coisa")

    assert resultado.resposta is None
    assert resultado.resultados[0].titulo == ""
    assert resultado.resultados[0].trecho == ""
    assert resultado.resultados[0].dominio == ""


def test_sem_chave_levanta_sem_configuracao(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "   ")

    with pytest.raises(FonteIndisponivelError) as info:
        WebClient().buscar("selic")

    assert info.value.causa == "sem_configuracao"
    assert info.value.retryable is False
    assert "TAVILY_API_KEY" in info.value.detalhe
    assert FakeTavily.chamadas == []


def test_falha_da_tavily_vira_fonte_indisponivel():
    configurar_logs()
    causa_original = ReadTimeout("conexão parada")
    FakeTavily.erro = causa_original

    with pytest.raises(FonteIndisponivelError) as info:
        _cliente().buscar("selic")

    erro = info.value
    assert erro.fonte == "Tavily"
    assert erro.causa == "timeout"
    assert erro.retryable is True
    assert erro.__cause__ is causa_original
    assert str(erro).endswith("Vale tentar de novo.")
