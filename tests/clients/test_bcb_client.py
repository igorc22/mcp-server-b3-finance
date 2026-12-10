from datetime import date

import pytest
import requests

from mcp_server_b3.clients import bcb_client
from mcp_server_b3.clients.bcb_client import BCBClient
from mcp_server_b3.core.exceptions import FonteIndisponivelError, ParametroInvalidoError


class RespostaFake:
    """Imita a resposta do requests: status, JSON e raise_for_status."""

    def __init__(self, dados=None, status_code=200):
        self._dados = dados
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def json(self):
        return self._dados


def _substituir_get(monkeypatch, funcao):
    monkeypatch.setattr(bcb_client.requests, "get", funcao)


def test_consultar_indicador_converte_valor_com_virgula(monkeypatch):
    _substituir_get(monkeypatch, lambda url, timeout: RespostaFake([{"data": "13/11/2026", "valor": "13,45"}]))

    ind = BCBClient().consultar_indicador("SELIC")

    assert ind.valor == 13.45
    assert ind.codigo_bcb == 432
    assert ind.unidade == "% a.a."
    assert ind.nome == "Taxa Selic Meta"
    assert ind.data_referencia == "13/11/2026"


def test_timeout_vira_fonte_indisponivel_retryable(monkeypatch):
    def get_com_timeout(url, timeout):
        raise requests.exceptions.ReadTimeout("demorou")

    _substituir_get(monkeypatch, get_com_timeout)

    with pytest.raises(FonteIndisponivelError) as info:
        BCBClient().consultar_indicador("SELIC")

    assert info.value.causa == "timeout"
    assert info.value.retryable is True
    assert info.value.fonte == "Banco Central (SGS)"


def test_http_500_vira_http_5xx(monkeypatch):
    _substituir_get(monkeypatch, lambda url, timeout: RespostaFake(status_code=500))

    with pytest.raises(FonteIndisponivelError) as info:
        BCBClient().consultar_indicador("SELIC")

    assert info.value.causa == "http_5xx"
    assert info.value.retryable is True


def test_chave_invalida_levanta_parametro_invalido(monkeypatch):
    def nao_deve_chamar(url, timeout):
        raise AssertionError("não deveria chamar a API com chave inválida")

    _substituir_get(monkeypatch, nao_deve_chamar)

    with pytest.raises(ParametroInvalidoError) as info:
        BCBClient().consultar_indicador("selic2")

    assert info.value.parametro == "indicador"
    assert "SELIC, CDI, IPCA_12M, DOLAR_PTAX" in str(info.value)


def test_chave_minuscula_funciona(monkeypatch):
    _substituir_get(monkeypatch, lambda url, timeout: RespostaFake([{"data": "13/11/2026", "valor": "13,45"}]))

    ind = BCBClient().consultar_indicador("selic")

    assert ind.codigo_bcb == 432


def test_resposta_vazia_vira_resposta_invalida(monkeypatch):
    _substituir_get(monkeypatch, lambda url, timeout: RespostaFake([]))

    with pytest.raises(FonteIndisponivelError) as info:
        BCBClient().consultar_indicador("SELIC")

    assert info.value.causa == "resposta_invalida"
    assert info.value.retryable is False


def test_consultar_todos_pula_serie_que_falha(monkeypatch):
    def get_sem_selic(url, timeout):
        if "bcdata.sgs.432/" in url:
            raise requests.exceptions.ReadTimeout("demorou")
        return RespostaFake([{"data": "13/11/2026", "valor": "1,0"}])

    _substituir_get(monkeypatch, get_sem_selic)

    resultados, falhas = BCBClient().consultar_todos()

    assert len(resultados) == 3
    assert all(ind.codigo_bcb != 432 for ind in resultados)
    assert len(falhas) == 1
    assert falhas[0].fonte == "Banco Central (SGS)"
    assert falhas[0].causa == "timeout"
    assert falhas[0].detalhe == "SELIC"


def test_consultar_todos_com_tudo_falhando_levanta_erro_agregado(monkeypatch):
    def get_sempre_timeout(url, timeout):
        raise requests.exceptions.ReadTimeout("demorou")

    _substituir_get(monkeypatch, get_sempre_timeout)

    with pytest.raises(FonteIndisponivelError) as info:
        BCBClient().consultar_todos()

    assert info.value.retryable is True
    assert "4 séries" in str(info.value)


@pytest.mark.parametrize(
    "item",
    [
        {"data": "13/11/2026", "valor": None},
        {"data": "13/11/2026"},
        {"data": "13/11/2026", "valor": ""},
    ],
    ids=["valor_null", "sem_chave_valor", "valor_vazio"],
)
def test_observacao_sem_valor_vira_resposta_invalida(monkeypatch, item):
    _substituir_get(monkeypatch, lambda url, timeout: RespostaFake([item]))

    with pytest.raises(FonteIndisponivelError) as info:
        BCBClient().consultar_indicador("SELIC")

    assert info.value.causa == "resposta_invalida"
    assert info.value.retryable is False


def test_falhas_de_consultar_todos_guardam_a_excecao_original(monkeypatch):
    def get_sem_selic(url, timeout):
        if "bcdata.sgs.432/" in url:
            raise requests.exceptions.ReadTimeout("demorou")
        return RespostaFake([{"data": "13/11/2026", "valor": "1,0"}])

    _substituir_get(monkeypatch, get_sem_selic)

    _, falhas = BCBClient().consultar_todos()

    assert isinstance(falhas[0].__cause__, requests.exceptions.ReadTimeout)


def test_erro_agregado_lista_cada_serie_com_a_causa(monkeypatch):
    def get_sempre_timeout(url, timeout):
        raise requests.exceptions.ReadTimeout("demorou")

    _substituir_get(monkeypatch, get_sempre_timeout)

    with pytest.raises(FonteIndisponivelError) as info:
        BCBClient().consultar_todos()

    mensagem = str(info.value)
    assert "4 séries" in mensagem
    assert "SELIC: timeout" in mensagem
    assert "DOLAR_PTAX: timeout" in mensagem
    assert isinstance(info.value.__cause__.__cause__, requests.exceptions.ReadTimeout)


def test_consulta_vai_ate_hoje_e_usa_a_observacao_mais_recente(monkeypatch):
    urls = []

    def get(url, timeout):
        urls.append(url)
        return RespostaFake([{"data": "11/11/2026", "valor": "13,70"}, {"data": "12/11/2026", "valor": "13,75"}])

    _substituir_get(monkeypatch, get)

    indicador = bcb_client.BCBClient().consultar_indicador("SELIC")

    assert indicador.data_referencia == "12/11/2026"
    assert indicador.valor == 13.75
    assert f"dataFinal={date.today().strftime('%d/%m/%Y')}" in urls[0]
    assert "dataInicial=" in urls[0]


def test_cdi_diario_converte_data_e_aceita_ponto_e_virgula(monkeypatch):
    urls = []

    def get(url, timeout):
        urls.append(url)
        return RespostaFake([
            {"data": "05/12/2026", "valor": "0.050788"},
            {"data": "08/12/2026", "valor": "0,050788"},
            {"data": "09/12/2026", "valor": ""},
        ])

    _substituir_get(monkeypatch, get)

    taxas = BCBClient().consultar_cdi_diario(date(2026, 12, 1), date(2026, 12, 9))

    assert [t.data for t in taxas] == ["2026-12-05", "2026-12-08"]
    assert [t.taxa_dia_pct for t in taxas] == [0.050788, 0.050788]
    assert "bcdata.sgs.12/" in urls[0]
    assert "dataInicial=01/12/2026" in urls[0]
    assert "dataFinal=09/12/2026" in urls[0]


def test_cdi_diario_vazio_vira_fonte_indisponivel(monkeypatch):
    _substituir_get(monkeypatch, lambda url, timeout: RespostaFake([]))

    with pytest.raises(FonteIndisponivelError) as info:
        BCBClient().consultar_cdi_diario(date(2026, 12, 1), date(2026, 12, 9))

    assert info.value.fonte == "Banco Central (SGS)"


def test_cdi_diario_com_timeout_e_retryable(monkeypatch):
    def get_com_timeout(url, timeout):
        raise requests.exceptions.ReadTimeout("demorou")

    _substituir_get(monkeypatch, get_com_timeout)

    with pytest.raises(FonteIndisponivelError) as info:
        BCBClient().consultar_cdi_diario(date(2026, 12, 1), date(2026, 12, 9))

    assert info.value.causa == "timeout"
    assert info.value.retryable is True
