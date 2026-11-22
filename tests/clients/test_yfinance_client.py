import datetime
import json
from types import SimpleNamespace

import pandas as pd
import pytest
import requests
from yfinance.exceptions import YFPricesMissingError

from mcp_server_b3.clients import yfinance_client
from mcp_server_b3.clients.yfinance_client import YFinanceClient
from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.logs import configurar_logs


class ErroHttp(Exception):
    """Imita um erro com código HTTP anexado."""

    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class _DadosPrivadosFake:
    """Imita ativo._data, a API privada que devolve a série de moeda do Yahoo."""

    def __init__(self, ticker):
        self._ticker = ticker

    def cache_get(self, url):
        self._ticker.urls_consultadas.append(url)
        serie = self._ticker._serie_moeda
        if isinstance(serie, BaseException):
            raise serie
        if isinstance(serie, str):
            return SimpleNamespace(text=serie)
        return SimpleNamespace(text=json.dumps(serie))


class FakeTicker:
    """Imita yf.Ticker: `info` pode ser um dict ou uma exceção; `history` devolve o DataFrame dado."""

    def __init__(self, info=None, erro_info=None, historico=None, erro_historico=None,
                 trimestral=None, erro_trimestral=None, anual=None, erro_anual=None,
                 serie_moeda=None):
        self._serie_moeda = serie_moeda if serie_moeda is not None else RuntimeError("série não configurada")
        self._data = _DadosPrivadosFake(self)
        self.urls_consultadas = []
        self._info = info if info is not None else {}
        self._erro_info = erro_info
        self._historico = historico if historico is not None else pd.DataFrame()
        self._erro_historico = erro_historico
        self._trimestral = trimestral if trimestral is not None else pd.DataFrame()
        self._erro_trimestral = erro_trimestral
        self._anual = anual if anual is not None else (pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
        self._erro_anual = erro_anual

    @property
    def info(self):
        if self._erro_info is not None:
            raise self._erro_info
        return self._info

    @property
    def quarterly_financials(self):
        if self._erro_trimestral is not None:
            raise self._erro_trimestral
        return self._trimestral

    def _demonstrativo_anual(self, posicao):
        if self._erro_anual is not None:
            raise self._erro_anual
        return self._anual[posicao]

    @property
    def financials(self):
        return self._demonstrativo_anual(0)

    @property
    def balance_sheet(self):
        return self._demonstrativo_anual(1)

    @property
    def cashflow(self):
        return self._demonstrativo_anual(2)

    def history(self, period, raise_errors=False):
        if self._erro_historico is not None:
            if raise_errors:
                raise self._erro_historico
            return pd.DataFrame()
        return self._historico


def _trocar_ticker(monkeypatch, **kwargs):
    fake = FakeTicker(**kwargs)
    monkeypatch.setattr(yfinance_client, "yf", SimpleNamespace(Ticker=lambda simbolo: fake))
    return fake


def _serie(*pares):
    """Série de lucro trimestral do Yahoo: pares (asOfDate, currencyCode)."""
    valores = [{"asOfDate": data, "currencyCode": moeda, "reportedValue": {"raw": 1.0}} for data, moeda in pares]
    return {"timeseries": {"result": [{"meta": {"type": ["quarterlyNetIncome"]}, "quarterlyNetIncome": valores}]}}


def _info_nao_pode_ser_lido():
    return RuntimeError("info não deveria ser lido para a moeda")


def test_info_sem_preco_devolve_none(monkeypatch):
    _trocar_ticker(monkeypatch, info={"longName": "Petrobras"})

    assert YFinanceClient().buscar_cotacao("PETR4") is None


def test_historico_do_ibov_nao_recebe_sufixo_e_a_acao_recebe_sa(monkeypatch):
    simbolos = []
    fake = FakeTicker()

    def fake_ticker(simbolo):
        simbolos.append(simbolo)
        return fake

    monkeypatch.setattr(yfinance_client, "yf", SimpleNamespace(Ticker=fake_ticker))
    client = YFinanceClient()
    client.buscar_historico("^BVSP", periodo="1y")
    client.buscar_historico("PETR4", periodo="1y")

    assert simbolos == ["^BVSP", "PETR4.SA"]


def test_historico_vazio_devolve_lista_vazia(monkeypatch):
    _trocar_ticker(monkeypatch, historico=pd.DataFrame())

    assert YFinanceClient().buscar_historico("PETR4") == []


def test_historico_com_nan_mantem_a_serie_e_devolve_none_nos_campos(monkeypatch):
    historico = pd.DataFrame(
        {
            "Open": [10.456, 11.0],
            "High": [12.0, 13.0],
            "Low": [9.0, 10.0],
            "Close": [11.5, float("nan")],
            "Volume": [float("nan"), 2000.0],
        },
        index=pd.to_datetime(["2026-11-10", "2026-11-11"]),
    )
    _trocar_ticker(monkeypatch, historico=historico)

    resultado = YFinanceClient().buscar_historico("PETR4")

    assert len(resultado) == 2
    assert resultado[0] == {
        "data": "2026-11-10",
        "abertura": 10.46,
        "maxima": 12.0,
        "minima": 9.0,
        "fechamento": 11.5,
        "volume": None,
    }
    assert resultado[1]["fechamento"] is None
    assert resultado[1]["volume"] == 2000
    assert isinstance(resultado[1]["volume"], int)


def test_historico_sem_coluna_devolve_none_e_nunca_zero(monkeypatch):
    historico = pd.DataFrame(
        {"Open": [10.0], "Close": [10.5]},
        index=pd.to_datetime(["2026-11-10"]),
    )
    _trocar_ticker(monkeypatch, historico=historico)

    linha = YFinanceClient().buscar_historico("PETR4")[0]

    assert linha["maxima"] is None
    assert linha["minima"] is None
    assert linha["volume"] is None


def test_variacao_do_dia_ja_vem_em_percentual(monkeypatch):
    _trocar_ticker(monkeypatch, info={"currentPrice": 45.19, "regularMarketChangePercent": 1.0961921})

    cotacao = YFinanceClient().buscar_cotacao("PETR4")

    assert cotacao.variacao_dia_pct == pytest.approx(1.0961921)


def test_dividend_yield_ja_vem_em_percentual_e_roe_margem_sao_fracoes(monkeypatch):
    info = {"dividendYield": 8.2, "returnOnEquity": 0.32233003, "profitMargins": 0.23963}
    _trocar_ticker(monkeypatch, info=info)

    indicadores = YFinanceClient().buscar_indicadores("PETR4")

    assert indicadores.dividend_yield_pct == 8.2
    assert indicadores.roe_pct == pytest.approx(32.233003)
    assert indicadores.margem_liquida_pct == 23.96


def test_variacao_e_dividend_yield_ausentes_ficam_none(monkeypatch):
    _trocar_ticker(monkeypatch, info={"currentPrice": 45.19})

    cotacao = YFinanceClient().buscar_cotacao("PETR4")
    indicadores = YFinanceClient().buscar_indicadores("PETR4")

    assert cotacao.variacao_dia_pct is None
    assert indicadores.dividend_yield_pct is None


def test_queda_de_rede_no_historico_vira_fonte_indisponivel(monkeypatch):
    _trocar_ticker(monkeypatch, erro_historico=requests.exceptions.ConnectionError("sem rede"))

    with pytest.raises(FonteIndisponivelError) as info:
        YFinanceClient().buscar_historico("PETR4")

    assert info.value.causa == "conexao"
    assert info.value.retryable is True
    assert info.value.fonte == "yfinance"


def test_info_vazio_nos_indicadores_devolve_none(monkeypatch):
    _trocar_ticker(monkeypatch, info={})

    assert YFinanceClient().buscar_indicadores("ZZZZ9") is None


def _financas_trimestrais(lucro, receita, datas):
    """Imita quarterly_financials: linhas são os itens, colunas são as datas de fechamento."""
    return pd.DataFrame(
        [lucro, receita],
        index=["Net Income", "Total Revenue"],
        columns=pd.to_datetime(datas),
    )


def test_trimestral_devolve_do_mais_recente_ao_mais_antigo_com_moeda(monkeypatch):
    trimestral = _financas_trimestrais(
        lucro=[1_000.0, 3_000.0, 2_000.0],
        receita=[10_000.0, 30_000.0, 20_000.0],
        datas=["2026-03-31", "2026-06-30", "2025-12-31"],
    )
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), trimestral=trimestral)

    historico = YFinanceClient().buscar_trimestral("WEGE3")

    assert historico.ticker == "WEGE3"
    assert historico.moeda == "BRL"
    assert historico.fonte == "YFinance"
    assert [t.data_fim.isoformat() for t in historico.trimestres] == ["2026-06-30", "2026-03-31", "2025-12-31"]
    assert [t.lucro_liquido for t in historico.trimestres] == [3_000.0, 1_000.0, 2_000.0]
    assert [t.receita for t in historico.trimestres] == [30_000.0, 10_000.0, 20_000.0]


def test_trimestral_com_nan_em_lucro_devolve_none_no_campo(monkeypatch):
    trimestral = _financas_trimestrais(
        lucro=[float("nan"), 1_000.0],
        receita=[10_000.0, 9_000.0],
        datas=["2026-06-30", "2026-03-31"],
    )
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), trimestral=trimestral)

    historico = YFinanceClient().buscar_trimestral("WEGE3")

    assert historico.trimestres[0].lucro_liquido is None
    assert historico.trimestres[0].receita == 10_000.0
    assert historico.trimestres[1].lucro_liquido == 1_000.0


def test_trimestral_vazio_devolve_none(monkeypatch):
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), trimestral=pd.DataFrame())

    assert YFinanceClient().buscar_trimestral("WEGE3") is None


def test_trimestral_sem_linha_de_receita_deixa_receita_none_em_todos(monkeypatch):
    trimestral = pd.DataFrame(
        [[1_000.0, 2_000.0]],
        index=["Net Income"],
        columns=pd.to_datetime(["2026-06-30", "2026-03-31"]),
    )
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), trimestral=trimestral)

    historico = YFinanceClient().buscar_trimestral("WEGE3")

    assert [t.lucro_liquido for t in historico.trimestres] == [1_000.0, 2_000.0]
    assert [t.receita for t in historico.trimestres] == [None, None]


def test_trimestral_sem_linha_de_lucro_devolve_none(monkeypatch):
    trimestral = pd.DataFrame(
        [[10_000.0]],
        index=["Total Revenue"],
        columns=pd.to_datetime(["2026-06-30"]),
    )
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), trimestral=trimestral)

    assert YFinanceClient().buscar_trimestral("WEGE3") is None


CHAVES_ANUAIS = {
    "Net Income", "Total Revenue", "Cost Of Revenue", "Total Assets",
    "Current Liabilities", "Current Assets", "Ordinary Shares Number", "Operating Cash Flow",
}


def _anual(linhas, datas):
    """Imita um demonstrativo anual: linhas são os itens, colunas são as datas de fechamento."""
    valores = [valores_da_linha[-len(datas):] for valores_da_linha in linhas.values()]
    return pd.DataFrame(valores, index=list(linhas.keys()), columns=pd.to_datetime(datas))


def _anual_completo(datas=("2024-12-31", "2025-12-31")):
    """Três demonstrativos com dois anos em ordem crescente; o último ano é o atual."""
    financas = _anual({
        "Net Income": [80.0, 100.0],
        "Total Revenue": [900.0, 1000.0],
        "Cost Of Revenue": [600.0, 600.0],
    }, datas)
    balanco = _anual({
        "Total Assets": [900.0, 1000.0],
        "Current Liabilities": [350.0, 300.0],
        "Current Assets": [500.0, 600.0],
        "Ordinary Shares Number": [50.0, 50.0],
    }, datas)
    fluxo = _anual({"Operating Cash Flow": [90.0, 150.0]}, datas)
    return financas, balanco, fluxo


def test_demonstrativos_separa_atual_de_anterior_nas_chaves_certas(monkeypatch):
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), anual=_anual_completo())

    demonstrativos = YFinanceClient().buscar_demonstrativos("WEGE3")

    assert demonstrativos.ticker == "WEGE3"
    assert demonstrativos.moeda == "BRL"
    assert demonstrativos.fonte == "YFinance"
    assert demonstrativos.atual == {
        "Net Income": 100.0,
        "Total Revenue": 1000.0,
        "Cost Of Revenue": 600.0,
        "Total Assets": 1000.0,
        "Current Liabilities": 300.0,
        "Current Assets": 600.0,
        "Ordinary Shares Number": 50.0,
        "Operating Cash Flow": 150.0,
    }
    assert demonstrativos.anterior == {
        "Net Income": 80.0,
        "Total Revenue": 900.0,
        "Cost Of Revenue": 600.0,
        "Total Assets": 900.0,
        "Current Liabilities": 350.0,
        "Current Assets": 500.0,
        "Ordinary Shares Number": 50.0,
        "Operating Cash Flow": 90.0,
    }


def test_demonstrativos_com_nan_devolve_none_no_campo(monkeypatch):
    financas, balanco, fluxo = _anual_completo()
    financas.loc["Net Income", pd.Timestamp("2025-12-31")] = float("nan")
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), anual=(financas, balanco, fluxo))

    demonstrativos = YFinanceClient().buscar_demonstrativos("WEGE3")

    assert demonstrativos.atual["Net Income"] is None
    assert demonstrativos.anterior["Net Income"] == 80.0
    assert demonstrativos.atual["Total Assets"] == 1000.0


def test_demonstrativos_com_uma_coluna_deixa_anterior_todo_none(monkeypatch):
    _trocar_ticker(
        monkeypatch,
        serie_moeda=_serie(("2026-09-30", "BRL")),
        anual=_anual_completo(datas=("2025-12-31",)),
    )

    demonstrativos = YFinanceClient().buscar_demonstrativos("WEGE3")

    assert set(demonstrativos.anterior) == CHAVES_ANUAIS
    assert all(valor is None for valor in demonstrativos.anterior.values())
    assert demonstrativos.atual["Net Income"] == 100.0


def test_banco_sem_current_assets_liabilities_e_cost_devolve_none_nessas_chaves(monkeypatch):
    financas = _anual({"Net Income": [80.0, 100.0], "Total Revenue": [900.0, 1000.0]},
                      ["2024-12-31", "2025-12-31"])
    balanco = _anual({"Total Assets": [900.0, 1000.0], "Ordinary Shares Number": [50.0, 50.0]},
                     ["2024-12-31", "2025-12-31"])
    fluxo = _anual({"Operating Cash Flow": [90.0, 150.0]}, ["2024-12-31", "2025-12-31"])
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), anual=(financas, balanco, fluxo))

    demonstrativos = YFinanceClient().buscar_demonstrativos("ITUB4")

    for chave in ("Current Assets", "Current Liabilities", "Cost Of Revenue"):
        assert demonstrativos.atual[chave] is None
        assert demonstrativos.anterior[chave] is None
    assert demonstrativos.atual["Total Assets"] == 1000.0


def test_demonstrativo_vazio_nao_derruba_os_outros(monkeypatch):
    _, balanco, fluxo = _anual_completo()
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), anual=(pd.DataFrame(), balanco, fluxo))

    demonstrativos = YFinanceClient().buscar_demonstrativos("WEGE3")

    assert demonstrativos.atual["Net Income"] is None
    assert demonstrativos.atual["Total Assets"] == 1000.0
    assert demonstrativos.atual["Operating Cash Flow"] == 150.0


def test_tres_demonstrativos_vazios_devolvem_none(monkeypatch):
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")))

    assert YFinanceClient().buscar_demonstrativos("WEGE3") is None


def test_moeda_do_trimestral_vem_da_serie_em_usd_mesmo_com_info_brl(monkeypatch):
    # VALE3: o info diz BRL, mas a série e os valores estão em dólar
    trimestral = _financas_trimestrais(
        lucro=[1_000.0, 2_000.0], receita=[10_000.0, 20_000.0], datas=["2026-03-31", "2026-06-30"],
    )
    _trocar_ticker(
        monkeypatch,
        info={"financialCurrency": "BRL"},
        trimestral=trimestral,
        serie_moeda=_serie(("2026-09-30", "USD")),
    )

    historico = YFinanceClient().buscar_trimestral("VALE3")

    assert historico.moeda == "USD"
    assert [t.lucro_liquido for t in historico.trimestres] == [2_000.0, 1_000.0]


def test_moeda_da_serie_e_a_do_maior_as_of_date(monkeypatch):
    trimestral = _financas_trimestrais(lucro=[1_000.0, 2_000.0], receita=[1.0, 2.0], datas=["2026-03-31", "2026-06-30"])
    serie = _serie(("2025-12-31", "BRL"), ("2026-06-30", "USD"), ("2026-03-31", "BRL"))
    _trocar_ticker(monkeypatch, erro_info=_info_nao_pode_ser_lido(), trimestral=trimestral, serie_moeda=serie)

    assert YFinanceClient().buscar_trimestral("PETR4").moeda == "USD"


def test_url_da_serie_leva_o_simbolo_com_sa_e_o_periodo(monkeypatch):
    trimestral = _financas_trimestrais(lucro=[1_000.0], receita=[1.0], datas=["2026-03-31"])
    fake = _trocar_ticker(
        monkeypatch,
        erro_info=_info_nao_pode_ser_lido(),
        trimestral=trimestral,
        serie_moeda=_serie(("2026-03-31", "USD")),
    )

    YFinanceClient().buscar_trimestral("VALE3")

    inicio = int(datetime.datetime(2016, 12, 31).timestamp())
    assert len(fake.urls_consultadas) == 1
    url = fake.urls_consultadas[0]
    assert url.startswith(
        "https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/VALE3.SA"
    )
    assert "symbol=VALE3.SA&type=quarterlyNetIncome" in url
    assert f"period1={inicio}&period2=" in url


def test_demonstrativos_moeda_vem_da_serie_e_info_nao_e_lido(monkeypatch):
    _trocar_ticker(
        monkeypatch,
        erro_info=_info_nao_pode_ser_lido(),
        anual=_anual_completo(),
        serie_moeda=_serie(("2025-12-31", "USD")),
    )

    demonstrativos = YFinanceClient().buscar_demonstrativos("VALE3")

    assert demonstrativos.moeda == "USD"
    assert demonstrativos.atual["Net Income"] == 100.0


@pytest.mark.parametrize(
    "info, sector, esperado",
    [
        ({"totalDebt": 100, "totalCash": 40, "ebitda": 30}, "Industrials", 2.0),
        ({"totalDebt": 100, "totalCash": 40}, None, None),
        ({"totalDebt": 100, "totalCash": 40, "ebitda": 30}, "Financial Services", None),
    ],
    ids=["calcula", "sem_ebitda", "banco_nao_tem"],
)
def test_divida_liquida_ebitda_nos_indicadores(monkeypatch, info, sector, esperado):
    _trocar_ticker(monkeypatch, info={"currentPrice": 40.0, "sector": sector, **info})

    assert YFinanceClient().buscar_indicadores("WEGE3").divida_liquida_ebitda == esperado


AUSENCIAS = [
    ("buscar_cotacao", "erro_info", ErroHttp(404), None),
    ("buscar_indicadores", "erro_info", ErroHttp(404), None),
    ("buscar_historico", "erro_historico", ErroHttp(404), []),
    ("buscar_historico", "erro_historico", YFPricesMissingError("ZZZZ9.SA", "sem dados"), []),
    ("buscar_trimestral", "erro_trimestral", ErroHttp(404), None),
    ("buscar_demonstrativos", "erro_anual", ErroHttp(404), None),
]


@pytest.mark.parametrize("metodo, campo, erro, esperado", AUSENCIAS)
def test_ticker_inexistente_devolve_ausencia_sem_erro(monkeypatch, metodo, campo, erro, esperado):
    _trocar_ticker(monkeypatch, **{campo: erro})

    assert getattr(YFinanceClient(), metodo)("XYZW3") == esperado


@pytest.mark.parametrize(
    "metodo, campo",
    [
        ("buscar_cotacao", "erro_info"),
        ("buscar_trimestral", "erro_trimestral"),
        ("buscar_demonstrativos", "erro_anual"),
    ],
)
def test_timeout_vira_fonte_indisponivel_retryable(monkeypatch, metodo, campo):
    _trocar_ticker(monkeypatch, **{campo: requests.exceptions.ReadTimeout("demorou")})

    with pytest.raises(FonteIndisponivelError) as info:
        getattr(YFinanceClient(), metodo)("WEGE3")

    assert info.value.causa == "timeout"
    assert info.value.retryable is True
    assert info.value.fonte == "yfinance"


METODOS_COM_MOEDA = ["buscar_trimestral", "buscar_demonstrativos"]


def _ticker_com_os_dois_balancos(monkeypatch, serie_moeda):
    """Um ticker com trimestral e anual completos, para testar a moeda dos dois métodos."""
    trimestral = _financas_trimestrais(lucro=[1_000.0], receita=[1.0], datas=["2026-03-31"])
    return _trocar_ticker(
        monkeypatch,
        info={"financialCurrency": "BRL"},
        trimestral=trimestral,
        anual=_anual_completo(),
        serie_moeda=serie_moeda,
    )


@pytest.mark.parametrize("metodo", METODOS_COM_MOEDA)
def test_cache_get_levantando_deixa_moeda_none_registra_e_mantem_os_dados(monkeypatch, capsys, metodo):
    configurar_logs("INFO")
    _ticker_com_os_dois_balancos(monkeypatch, RuntimeError("API privada mudou de nome"))

    resultado = getattr(YFinanceClient(), metodo)("WEGE3")

    assert resultado.moeda is None
    ultima = json.loads(capsys.readouterr().err.splitlines()[-1])
    assert ultima["evento"] == "moeda_nao_confirmada"
    assert ultima["nivel"] == "WARNING"
    assert ultima["ticker"] == "WEGE3.SA"
    assert ultima["tipo_original"] == "RuntimeError"
    assert "API privada mudou" not in json.dumps(ultima)


@pytest.mark.parametrize("metodo", METODOS_COM_MOEDA)
@pytest.mark.parametrize(
    "serie",
    ["isto não é json", {"timeseries": {"result": []}}, _serie()],
    ids=["json_invalido", "result_vazio", "serie_sem_valores"],
)
def test_serie_invalida_ou_sem_moeda_deixa_moeda_none(monkeypatch, metodo, serie):
    configurar_logs("INFO")
    _ticker_com_os_dois_balancos(monkeypatch, serie)

    assert getattr(YFinanceClient(), metodo)("WEGE3").moeda is None


def test_buscar_trimestral_traz_lucro_bruto(monkeypatch):
    trimestral = pd.DataFrame(
        [[1_000.0, 2_000.0], [10_000.0, 20_000.0], [4_000.0, 8_000.0]],
        index=["Net Income", "Total Revenue", "Gross Profit"],
        columns=pd.to_datetime(["2026-03-31", "2026-06-30"]),
    )
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), trimestral=trimestral)

    historico = YFinanceClient().buscar_trimestral("WEGE3")

    assert [t.data_fim.isoformat() for t in historico.trimestres] == ["2026-06-30", "2026-03-31"]
    assert [t.lucro_bruto for t in historico.trimestres] == [8_000.0, 4_000.0]


def test_buscar_trimestral_sem_gross_profit_deixa_none(monkeypatch):
    trimestral = _financas_trimestrais(
        lucro=[1_000.0, 2_000.0],
        receita=[10_000.0, 20_000.0],
        datas=["2026-06-30", "2026-03-31"],
    )
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), trimestral=trimestral)

    historico = YFinanceClient().buscar_trimestral("WEGE3")

    assert [t.lucro_bruto for t in historico.trimestres] == [None, None]
    assert [t.lucro_liquido for t in historico.trimestres] == [1_000.0, 2_000.0]


def test_buscar_trimestral_limita_a_oito_trimestres(monkeypatch):
    cronologia = [
        "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31", "2025-03-31",
        "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30",
    ]
    # colunas fora de ordem de propósito: o corte tem que vir depois de ordenar
    embaralhadas = [cronologia[i] for i in (4, 0, 9, 2, 7, 1, 8, 3, 6, 5)]
    lucro = [float(cronologia.index(data)) for data in embaralhadas]
    trimestral = pd.DataFrame(
        [lucro, [v * 10 for v in lucro]],
        index=["Net Income", "Total Revenue"],
        columns=pd.to_datetime(embaralhadas),
    )
    _trocar_ticker(monkeypatch, serie_moeda=_serie(("2026-09-30", "BRL")), trimestral=trimestral)

    historico = YFinanceClient().buscar_trimestral("WEGE3")

    esperados = list(reversed(cronologia))[:8]
    assert [t.data_fim.isoformat() for t in historico.trimestres] == esperados
    assert [t.lucro_liquido for t in historico.trimestres] == [float(cronologia.index(d)) for d in esperados]
