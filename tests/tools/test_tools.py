import asyncio

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server_b3.core.exceptions import FonteIndisponivelError, ParametroInvalidoError
from mcp_server_b3.core.models import (
    Aviso,
    IndicadorMacro,
    MetricasRisco,
    NoticiaFinanceira,
    PerfilEmpresa,
    TaxaDiaria,
)
from mcp_server_b3.server import create_server
from mcp_server_b3.tools.macro_tools import register_macro_tools
from mcp_server_b3.tools.market_tools import register_market_tools
from mcp_server_b3.tools.news_tools import register_news_tools
from mcp_server_b3.tools.risk_tools import register_risk_tools


class ServiceFalso:
    def obter_cotacao(self, ticker):
        raise FonteIndisponivelError("Brapi", "timeout", True)

    def obter_historico(self, ticker, periodo="1mo"):
        raise ParametroInvalidoError("periodo", "use 5d, 1mo, 3mo, 6mo, 1y, 2y ou 5y")


def test_create_server_registra_as_12_tools():
    nomes = {t.name for t in asyncio.run(create_server().list_tools())}
    assert nomes == {
        "get_stock_quote",
        "get_company_profile",
        "get_fundamental_data",
        "get_historical_prices",
        "get_quarterly_history",
        "get_piotroski_score",
        "detect_stock_anomalies",
        "get_economic_indicators",
        "get_cdi_history",
        "search_financial_news",
        "get_risk_metrics",
        "search_web",
    }


def test_erro_de_fonte_chega_ao_cliente_com_conselho_de_retry():
    mcp = FastMCP("t")
    register_market_tools(mcp, ServiceFalso())

    with pytest.raises(ToolError) as info:
        asyncio.run(mcp.call_tool("get_stock_quote", {"ticker": "PETR4"}))

    assert "Vale tentar de novo" in str(info.value)


class ServicePerfilFalso:
    def obter_perfil(self, ticker):
        perfil = PerfilEmpresa(ticker="WEGE3", nome="WEG S.A.", setor="Bens Industriais", fonte="Brapi")
        return perfil, [Aviso(fonte="Brapi", causa="sem_pares", retryable=False, detalhe=None)]


def test_get_company_profile_devolve_dados_e_avisos():
    mcp = FastMCP("t")
    register_market_tools(mcp, ServicePerfilFalso())

    _, corpo = asyncio.run(mcp.call_tool("get_company_profile", {"ticker": "WEGE3"}))

    assert corpo["dados"]["ticker"] == "WEGE3"
    assert corpo["dados"]["setor"] == "Bens Industriais"
    assert corpo["dados"]["pares"] is None
    assert corpo["avisos"] == [{"fonte": "Brapi", "causa": "sem_pares", "retryable": False, "detalhe": None}]


def test_periodo_invalido_chega_como_erro_claro():
    mcp = FastMCP("t")
    register_market_tools(mcp, ServiceFalso())

    with pytest.raises(ToolError) as info:
        asyncio.run(mcp.call_tool("get_historical_prices", {"ticker": "PETR4", "periodo": "10y"}))

    assert "periodo" in str(info.value)


SELIC = IndicadorMacro(nome="Taxa Selic Meta", codigo_bcb=432, valor=14.75, unidade="% a.a.", data_referencia="13/11/2026")
CDI = IndicadorMacro(nome="Taxa CDI Acumulada", codigo_bcb=4389, valor=14.65, unidade="% a.a.", data_referencia="13/11/2026")


class MacroServiceFalso:
    def obter_taxas_principais(self):
        falha = FonteIndisponivelError("Banco Central (SGS)", "timeout", True, "SELIC")
        return [SELIC, CDI], [Aviso.de_erro(falha)]

    def obter_indicador(self, nome):
        return SELIC

    def obter_cdi_diario(self, periodo):
        return [TaxaDiaria(data="2026-12-08", taxa_dia_pct=0.05)]


def _corpo_da_tool(mcp, nome, argumentos):
    _, corpo = asyncio.run(mcp.call_tool(nome, argumentos))
    return corpo


def test_indicadores_devolvem_dados_e_avisos():
    mcp = FastMCP("t")
    register_macro_tools(mcp, MacroServiceFalso())

    corpo = _corpo_da_tool(mcp, "get_economic_indicators", {})

    assert set(corpo) == {"dados", "avisos"}
    assert len(corpo["dados"]) == 2
    assert len(corpo["avisos"]) == 1
    assert corpo["avisos"][0]["fonte"] == "Banco Central (SGS)"
    assert "SELIC" in corpo["avisos"][0]["detalhe"]


def test_indicador_unico_nao_traz_avisos():
    mcp = FastMCP("t")
    register_macro_tools(mcp, MacroServiceFalso())

    corpo = _corpo_da_tool(mcp, "get_economic_indicators", {"indicador": "SELIC"})

    assert corpo["avisos"] == []
    assert len(corpo["dados"]) == 1


class NewsServiceFalso:
    def buscar_por_tema(self, tema, limite=5):
        noticia = NoticiaFinanceira(titulo="Selic mantida", url="https://ex.com/1", fonte="Valor")
        falha = FonteIndisponivelError("Tavily", "timeout", True)
        return [noticia], [Aviso.de_erro(falha)]


def test_noticias_devolvem_dados_e_avisos():
    mcp = FastMCP("t")
    register_news_tools(mcp, NewsServiceFalso())

    corpo = _corpo_da_tool(mcp, "search_financial_news", {"query": "selic"})

    assert set(corpo) == {"dados", "avisos"}
    assert [n["titulo"] for n in corpo["dados"]] == ["Selic mantida"]
    assert corpo["avisos"] == [{"fonte": "Tavily", "causa": "timeout", "retryable": True, "detalhe": None}]


class RiscoServiceFalso:
    def obter_metricas(self, ticker):
        metricas = MetricasRisco(
            ticker="PETR4", janela_pregoes=250, benchmark="^BVSP", selic_aa_pct=None,
            sharpe=None, sortino=None, max_drawdown_pct=-35.2, var_95_diario_pct=-2.1,
            beta=1.1, alpha_anual_pct=None, fonte="YFinance",
        )
        falha = FonteIndisponivelError("Banco Central (SGS)", "timeout", True)
        return metricas, [Aviso.de_erro(falha)]


def test_metricas_de_risco_devolvem_dados_e_avisos():
    mcp = FastMCP("t")
    register_risk_tools(mcp, RiscoServiceFalso())

    corpo = _corpo_da_tool(mcp, "get_risk_metrics", {"ticker": "PETR4"})

    assert set(corpo) == {"dados", "avisos"}
    assert corpo["dados"]["ticker"] == "PETR4"
    assert corpo["dados"]["sharpe"] is None
    assert corpo["avisos"][0]["fonte"] == "Banco Central (SGS)"


def test_cdi_history_devolve_dados_e_avisos():
    mcp = FastMCP("t")
    register_macro_tools(mcp, MacroServiceFalso())

    corpo = _corpo_da_tool(mcp, "get_cdi_history", {"periodo": "1y"})

    assert corpo == {"dados": [{"data": "2026-12-08", "taxa_dia_pct": 0.05}], "avisos": []}
