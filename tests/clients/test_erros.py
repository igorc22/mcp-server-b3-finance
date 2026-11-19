import json

import pytest
import requests

from mcp_server_b3.clients.erros import (
    agregar_falhas,
    classificar_excecao,
    e_nao_encontrado,
    falha_de_fonte,
)
from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.logs import configurar_logs


def _http_error(status: int) -> requests.exceptions.HTTPError:
    resposta = requests.Response()
    resposta.status_code = status
    return requests.exceptions.HTTPError(response=resposta)


class YFRateLimitError(Exception):
    """Imita a exceção de limite de taxa de uma biblioteca externa."""


class _ErroComStatus(Exception):
    def __init__(self, status_code: int):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class DNSError(Exception):
    """Imita o erro de resolução de nome do curl_cffi."""


class InvalidAPIKeyError(Exception):
    """Imita o erro de chave inválida do tavily."""


class gaierror(OSError):
    """Imita socket.gaierror."""


class _ErroNewsAPI(Exception):
    def __init__(self, codigo: str):
        super().__init__(codigo)
        self.exception = {"code": codigo}


CLASSIFICACOES = [
    pytest.param(requests.exceptions.ReadTimeout(), "timeout", True, id="timeout_de_leitura"),
    pytest.param(requests.exceptions.ConnectTimeout(), "timeout", True, id="connect_timeout_vence_como_timeout"),
    pytest.param(requests.exceptions.ConnectionError(), "conexao", True, id="erro_de_conexao"),
    pytest.param(DNSError("could not resolve host"), "conexao", True, id="dns"),
    pytest.param(gaierror("Name or service not known"), "conexao", True, id="gaierror"),
    pytest.param(_http_error(503), "http_5xx", True, id="http_5xx"),
    pytest.param(_http_error(429), "limite_de_taxa", True, id="http_429"),
    pytest.param(YFRateLimitError("Too many requests"), "limite_de_taxa", True, id="nome_com_ratelimit"),
    pytest.param(_ErroNewsAPI("rateLimited"), "limite_de_taxa", True, id="newsapi_rate_limited"),
    pytest.param(_http_error(401), "autenticacao", False, id="http_401"),
    pytest.param(_http_error(403), "autenticacao", False, id="http_403"),
    pytest.param(InvalidAPIKeyError("invalid key"), "autenticacao", False, id="tavily_chave_invalida"),
    pytest.param(_ErroNewsAPI("apiKeyInvalid"), "autenticacao", False, id="newsapi_chave_invalida"),
    pytest.param(_ErroComStatus(401), "autenticacao", False, id="codigo_http_vence_o_nome_da_classe"),
    pytest.param(_http_error(400), "requisicao_invalida", False, id="http_400"),
    pytest.param(ValueError("json"), "resposta_invalida", False, id="value_error"),
    pytest.param(RuntimeError("?"), "desconhecido", False, id="runtime_error"),
]


@pytest.mark.parametrize("excecao, causa, retryable", CLASSIFICACOES)
def test_classificar_excecao(excecao, causa, retryable):
    classe = classificar_excecao(excecao)
    assert (classe.causa, classe.retryable) == (causa, retryable)


def test_e_nao_encontrado_so_para_404():
    assert e_nao_encontrado(_ErroComStatus(404)) is True
    assert e_nao_encontrado(_ErroComStatus(500)) is False
    assert e_nao_encontrado(RuntimeError("?")) is False


def test_falha_de_fonte_devolve_excecao_classificada(capsys):
    configurar_logs()
    erro = falha_de_fonte("Brapi", "buscar_cotacao", requests.exceptions.ReadTimeout())
    assert isinstance(erro, FonteIndisponivelError)
    assert (erro.fonte, erro.causa, erro.retryable) == ("Brapi", "timeout", True)


def test_falha_de_fonte_registra_operacao_em_stderr(capsys):
    configurar_logs()
    falha_de_fonte("Brapi", "buscar_cotacao", requests.exceptions.ReadTimeout(), ticker="PETR4")
    captured = capsys.readouterr()
    assert captured.out == ""
    ultima = json.loads(captured.err.splitlines()[-1])
    assert ultima["evento"] == "erro"
    assert ultima["nivel"] == "WARNING"
    assert ultima["operacao"] == "buscar_cotacao"
    assert ultima["fonte"] == "Brapi"
    assert ultima["causa"] == "timeout"
    assert ultima["ticker"] == "PETR4"
    assert ultima["tipo_original"] == "ReadTimeout"


def test_agregar_falhas_com_uma_retryable():
    falhas = [
        FonteIndisponivelError("Brapi", causa="autenticacao", retryable=False),
        FonteIndisponivelError("yfinance", causa="timeout", retryable=True),
    ]
    agregado = agregar_falhas(falhas)
    assert agregado.retryable is True
    assert "Brapi" in agregado.fonte and "yfinance" in agregado.fonte


def test_agregar_falhas_deduplica_fontes_na_ordem_de_aparicao():
    falhas = [
        FonteIndisponivelError("Brapi", causa="timeout", retryable=True),
        FonteIndisponivelError("yfinance", causa="autenticacao", retryable=False),
        FonteIndisponivelError("Brapi", causa="conexao", retryable=True),
    ]
    agregado = agregar_falhas(falhas)
    assert agregado.fonte == "Brapi e yfinance"
    assert agregado.causa == "autenticacao, conexao, timeout"
    assert agregado.detalhe == "Brapi: timeout; yfinance: autenticacao; Brapi: conexao"
    assert agregado.retryable is True
