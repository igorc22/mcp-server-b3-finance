import asyncio

import pytest

from mcp_server_b3.clients.web_client import WebClient
from mcp_server_b3.core.exceptions import (
    FonteIndisponivelError,
    TickerNaoEncontradoError,
)
from mcp_server_b3.server import create_server
from mcp_server_b3.services.web_service import WebService

TOOLS_ESPERADAS = {
    "get_stock_quote",
    "get_fundamental_data",
    "get_historical_prices",
    "get_quarterly_history",
    "get_piotroski_score",
    "detect_stock_anomalies",
    "get_economic_indicators",
    "get_cdi_history",
    "search_financial_news",
    "get_risk_metrics",
    "get_company_profile",
    "search_web",
}


def test_mensagem_de_fonte_retryable_traz_a_marca():
    """Confere que a mensagem de falha temporária traz 'Vale tentar de novo'. O cliente do pipeline lê essa marca para decidir se repete."""
    assert "Vale tentar de novo" in str(FonteIndisponivelError("X", retryable=True))


def test_mensagem_de_fonte_nao_retryable_traz_a_marca():
    """Confere que a mensagem de falha permanente traz 'Tentar de novo não adianta'. O cliente do pipeline lê essa marca para não repetir."""
    assert "Tentar de novo não adianta" in str(FonteIndisponivelError("X", retryable=False))


def test_ticker_inexistente_traz_nao_encontrado():
    """Confere que o ticker inexistente traz 'não encontrado' na mensagem. O cliente do pipeline reconhece o caso por esse texto."""
    assert "não encontrado" in str(TickerNaoEncontradoError("ABCD3"))


def test_servidor_registra_as_12_tools():
    """Confere que o servidor expõe as 12 tools (9 da primeira versão, mais get_company_profile, search_web e get_cdi_history). O pipeline chama as tools pelo nome, então um nome trocado quebra o cliente. Usa o mesmo caminho do make check."""
    nomes = {t.name for t in asyncio.run(create_server().list_tools())}
    assert nomes == TOOLS_ESPERADAS


def test_busca_sem_chave_traz_causa_e_marca_de_nao_adianta(monkeypatch):
    """Confere que search_web sem TAVILY_API_KEY levanta sem_configuracao com a marca 'Tentar de novo não adianta'. O cliente do pipeline não deve repetir uma chave ausente."""
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    servico = WebService(WebClient())

    with pytest.raises(FonteIndisponivelError) as info:
        servico.buscar("lucro da WEG no 3T26")

    assert info.value.causa == "sem_configuracao"
    assert info.value.retryable is False
    assert "Tentar de novo não adianta" in str(info.value)
