import logging
from types import SimpleNamespace

import brapi
import httpx
import pytest

from mcp_server_b3.clients import brapi_client
from mcp_server_b3.clients.brapi_client import BrapiClient
from mcp_server_b3.core.exceptions import FonteIndisponivelError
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
