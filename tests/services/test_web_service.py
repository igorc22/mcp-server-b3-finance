import pytest

from mcp_server_b3.core.exceptions import FonteIndisponivelError, ParametroInvalidoError
from mcp_server_b3.core.models import ResultadoBusca, ResultadoWeb
from mcp_server_b3.services.web_service import WebService


class FakeWebClient:
    def __init__(self, erro=None):
        self.chamadas = []
        self.erro = erro

    def buscar(self, consulta, limite=5):
        self.chamadas.append((consulta, limite))
        if self.erro is not None:
            raise self.erro
        return ResultadoBusca(
            resposta="resumo",
            resultados=[ResultadoWeb(titulo="t", trecho="x", dominio="ex.com", url="https://ex.com")],
        )


def _servico(erro=None):
    client = FakeWebClient(erro)
    return WebService(web_client=client), client


def test_busca_devolve_resultado_e_lista_vazia_de_avisos():
    servico, client = _servico()

    resultado, avisos = servico.buscar("  lucro da WEG no 3T26  ", limite=4)

    assert resultado.resposta == "resumo"
    assert avisos == []
    assert client.chamadas == [("lucro da WEG no 3T26", 4)]


@pytest.mark.parametrize("consulta", ["", "   ", None])
def test_consulta_vazia_levanta_parametro_invalido(consulta):
    servico, client = _servico()

    with pytest.raises(ParametroInvalidoError):
        servico.buscar(consulta)

    assert client.chamadas == []


@pytest.mark.parametrize("limite", [0, 21, -1])
def test_limite_fora_de_1_a_20_levanta_parametro_invalido(limite):
    servico, client = _servico()

    with pytest.raises(ParametroInvalidoError):
        servico.buscar("selic", limite=limite)

    assert client.chamadas == []


@pytest.mark.parametrize("limite", [1, 20])
def test_limites_nas_bordas_sao_aceitos(limite):
    servico, client = _servico()

    servico.buscar("selic", limite=limite)

    assert client.chamadas == [("selic", limite)]


def test_falha_da_fonte_nao_vira_aviso_e_sobe_como_erro():
    erro = FonteIndisponivelError("Tavily", causa="http_5xx", retryable=True)
    servico, _ = _servico(erro)

    with pytest.raises(FonteIndisponivelError) as info:
        servico.buscar("selic")

    assert info.value is erro
