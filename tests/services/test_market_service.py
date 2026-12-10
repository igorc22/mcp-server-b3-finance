from datetime import date

import pytest

from mcp_server_b3.core.anomalias import sinais_trimestrais
from mcp_server_b3.core.exceptions import (
    FonteIndisponivelError,
    ParametroInvalidoError,
    TickerNaoEncontradoError,
)
from mcp_server_b3.core.models import (
    Cotacao,
    DemonstrativosAnuais,
    HistoricoTrimestral,
    IndicadoresFundamentalistas,
    ParDoSetor,
    ParesDoSetor,
    PerfilEmpresa,
    TrimestreLucro,
)
from mcp_server_b3.services.market_service import MarketService


def _cotacao(fonte="Brapi", preco=40.0, variacao=0.5):
    return Cotacao(ticker="PETR4", preco_atual=preco, variacao_dia_pct=variacao, fonte=fonte)


def _indicadores(pl=10.0, lpa=4.0, roe=15.0):
    return IndicadoresFundamentalistas(
        ticker="PETR4", preco_sobre_lucro=pl, lucro_por_acao=lpa, roe_pct=roe, fonte="yfinance"
    )


class FakeBrapi:
    def __init__(self, cotacao=None, erro=None):
        self.cotacao = cotacao
        self.erro = erro
        self.chamadas = []

    def buscar_cotacao(self, ticker):
        self.chamadas.append(("buscar_cotacao", ticker))
        if self.erro:
            raise self.erro
        return self.cotacao


class FakeYFinance:
    def __init__(self, cotacao=None, erro_cotacao=None, indicadores=None, historico=None, trimestral=None,
                 demonstrativos=None, erro_trimestral=None, erro_demonstrativos=None, erro_indicadores=None):
        self.cotacao = cotacao
        self.erro_cotacao = erro_cotacao
        self.indicadores = indicadores
        self.erro_indicadores = erro_indicadores
        self.historico = historico
        self.trimestral = trimestral
        self.demonstrativos = demonstrativos
        self.erro_trimestral = erro_trimestral
        self.erro_demonstrativos = erro_demonstrativos
        self.chamadas = []

    def buscar_trimestral(self, ticker):
        self.chamadas.append(("buscar_trimestral", ticker))
        if self.erro_trimestral:
            raise self.erro_trimestral
        return self.trimestral

    def buscar_demonstrativos(self, ticker):
        self.chamadas.append(("buscar_demonstrativos", ticker))
        if self.erro_demonstrativos:
            raise self.erro_demonstrativos
        return self.demonstrativos

    def buscar_cotacao(self, ticker):
        self.chamadas.append(("buscar_cotacao", ticker))
        if self.erro_cotacao:
            raise self.erro_cotacao
        return self.cotacao

    def buscar_indicadores(self, ticker):
        self.chamadas.append(("buscar_indicadores", ticker))
        if self.erro_indicadores:
            raise self.erro_indicadores
        return self.indicadores

    def buscar_historico(self, ticker, periodo="1mo"):
        self.chamadas.append(("buscar_historico", ticker, periodo))
        return self.historico


def _servico(brapi=None, yfinance=None):
    return MarketService(brapi_client=brapi or FakeBrapi(), yfinance_client=yfinance or FakeYFinance())


def test_cotacao_da_brapi_nao_chama_yfinance():
    yf = FakeYFinance()
    servico = _servico(brapi=FakeBrapi(cotacao=_cotacao("Brapi")), yfinance=yf)
    assert servico.obter_cotacao("petr4").fonte == "Brapi"
    assert yf.chamadas == []


def test_brapi_sem_dado_usa_yfinance():
    servico = _servico(brapi=FakeBrapi(cotacao=None), yfinance=FakeYFinance(cotacao=_cotacao("yfinance")))
    assert servico.obter_cotacao("PETR4").fonte == "yfinance"


def test_brapi_com_falha_retryable_usa_yfinance():
    erro = FonteIndisponivelError("Brapi", causa="timeout", retryable=True)
    servico = _servico(brapi=FakeBrapi(erro=erro), yfinance=FakeYFinance(cotacao=_cotacao("yfinance")))
    assert servico.obter_cotacao("PETR4").fonte == "yfinance"


def test_sem_cotacao_em_nenhuma_fonte_sem_falha_e_ticker_nao_encontrado():
    servico = _servico(brapi=FakeBrapi(cotacao=None), yfinance=FakeYFinance(cotacao=None))
    with pytest.raises(TickerNaoEncontradoError):
        servico.obter_cotacao("XXXX1")


def test_brapi_com_falha_retryable_e_yfinance_sem_dado_vira_fonte_indisponivel():
    erro = FonteIndisponivelError("Brapi", causa="timeout", retryable=True)
    servico = _servico(brapi=FakeBrapi(erro=erro), yfinance=FakeYFinance(cotacao=None))
    with pytest.raises(FonteIndisponivelError) as info:
        servico.obter_cotacao("PETR4")
    assert info.value.retryable is True


def test_as_duas_fontes_falhando_vira_fonte_indisponivel_com_as_duas():
    erro_brapi = FonteIndisponivelError("Brapi", causa="timeout", retryable=True)
    erro_yf = FonteIndisponivelError("yfinance", causa="http_5xx", retryable=True)
    servico = _servico(brapi=FakeBrapi(erro=erro_brapi), yfinance=FakeYFinance(erro_cotacao=erro_yf))
    with pytest.raises(FonteIndisponivelError) as info:
        servico.obter_cotacao("PETR4")
    assert info.value.fonte == "Brapi e yfinance"
    assert info.value.retryable is True
    assert "yfinance: http_5xx" in info.value.detalhe


@pytest.mark.parametrize(
    "metodo",
    ["obter_cotacao", "obter_indicadores", "obter_historico", "obter_historico_trimestral", "obter_piotroski", "detectar_anomalias"],
)
@pytest.mark.parametrize("ticker", ["", "..."])
def test_ticker_vazio_depois_de_sanitizar_e_parametro_invalido(metodo, ticker):
    yf = FakeYFinance()
    with pytest.raises(ParametroInvalidoError) as info:
        getattr(_servico(yfinance=yf), metodo)(ticker)
    assert info.value.parametro == "ticker"
    assert yf.chamadas == []


def test_historico_com_periodo_invalido_lista_os_validos():
    with pytest.raises(ParametroInvalidoError) as info:
        _servico().obter_historico("PETR4", periodo="2w")
    assert "5d" in str(info.value)


def test_historico_com_periodo_valido_passa_para_o_yfinance():
    historico = [{"data": "2026-11-12", "fechamento": None, "volume": 100.0}]
    yf = FakeYFinance(historico=historico)
    assert _servico(yfinance=yf).obter_historico("petr4", periodo="1mo") == historico
    assert yf.chamadas == [("buscar_historico", "PETR4", "1mo")]


def test_historico_do_ibov_usa_o_simbolo_do_indice():
    historico = [{"data": "2026-12-01", "fechamento": 1.0, "volume": 1}]
    yf = FakeYFinance(historico=historico)
    servico = _servico(yfinance=yf)

    assert servico.obter_historico("ibov", periodo="1y") == historico
    assert servico.obter_historico(" ^BVSP ", periodo="1y") == historico
    assert yf.chamadas == [("buscar_historico", "^BVSP", "1y"), ("buscar_historico", "^BVSP", "1y")]


def test_historico_de_acao_continua_sanitizado():
    yf = FakeYFinance(historico=[{"data": "2026-12-01", "fechamento": 1.0, "volume": 1}])
    _servico(yfinance=yf).obter_historico("petr4.sa", periodo="1mo")
    assert yf.chamadas == [("buscar_historico", "PETR4", "1mo")]


def test_lpa_consistente_com_pl_e_mantido():
    yf = FakeYFinance(cotacao=_cotacao(preco=40.0), indicadores=_indicadores(pl=10.0, lpa=4.0))
    assert _servico(yfinance=yf).obter_indicadores("PETR4").lucro_por_acao == 4.0


def test_lpa_inconsistente_com_pl_e_descartado():
    yf = FakeYFinance(cotacao=_cotacao(preco=40.0), indicadores=_indicadores(pl=10.0, lpa=2.0))
    assert _servico(yfinance=yf).obter_indicadores("PETR4").lucro_por_acao is None


def test_falha_na_checagem_de_cotacao_mantem_o_lpa():
    erro = FonteIndisponivelError("yfinance", causa="timeout", retryable=True)
    yf = FakeYFinance(erro_cotacao=erro, indicadores=_indicadores(pl=10.0, lpa=2.0))
    assert _servico(yfinance=yf).obter_indicadores("PETR4").lucro_por_acao == 2.0


def test_indicadores_none_vira_ticker_nao_encontrado():
    with pytest.raises(TickerNaoEncontradoError):
        _servico(yfinance=FakeYFinance(indicadores=None)).obter_indicadores("XXXX1")


def test_pl_negativo_e_anomalia_de_severidade_alta():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=-3.0, lpa=None, roe=None))
    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")
    assert resultado.possui_anomalia is True
    assert resultado.severidade == "alta"


def test_variacao_de_seis_por_cento_e_anomalia_media():
    yf = FakeYFinance(cotacao=_cotacao(variacao=6.0), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0))
    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=6.0)), yfinance=yf).detectar_anomalias("PETR4")
    assert resultado.possui_anomalia is True
    assert resultado.severidade == "media"


def test_historico_vazio_vira_ticker_nao_encontrado():
    with pytest.raises(TickerNaoEncontradoError):
        _servico(yfinance=FakeYFinance(historico=[])).obter_historico("XXXX1")


def test_trimestral_sem_dado_vira_ticker_nao_encontrado_com_mensagem_propria():
    with pytest.raises(TickerNaoEncontradoError) as info:
        _servico(yfinance=FakeYFinance(trimestral=None)).obter_historico_trimestral("XXXX1")
    assert str(info.value) == "Ticker 'XXXX1' não encontrado ou sem trimestres publicados pelo yfinance."


def test_trimestral_passa_o_ticker_normalizado_para_o_yfinance():
    historico = HistoricoTrimestral(ticker="PETR4", moeda="BRL", trimestres=[], fonte="YFinance")
    yf = FakeYFinance(trimestral=historico)
    assert _servico(yfinance=yf).obter_historico_trimestral("petr4") == historico
    assert yf.chamadas == [("buscar_trimestral", "PETR4")]


def _demonstrativos_saudaveis():
    atual = {
        "Net Income": 100.0, "Operating Cash Flow": 150.0, "Total Assets": 1000.0,
        "Current Liabilities": 300.0, "Current Assets": 600.0, "Ordinary Shares Number": 50.0,
        "Total Revenue": 1000.0, "Cost Of Revenue": 600.0,
    }
    anterior = {
        "Net Income": 80.0, "Operating Cash Flow": 90.0, "Total Assets": 900.0,
        "Current Liabilities": 350.0, "Current Assets": 500.0, "Ordinary Shares Number": 50.0,
        "Total Revenue": 900.0, "Cost Of Revenue": 600.0,
    }
    return DemonstrativosAnuais(ticker="WEGE3", moeda="BRL", atual=atual, anterior=anterior, fonte="YFinance")


def test_piotroski_sem_demonstrativos_vira_ticker_nao_encontrado_com_mensagem_propria():
    with pytest.raises(TickerNaoEncontradoError) as info:
        _servico(yfinance=FakeYFinance(demonstrativos=None)).obter_piotroski("XXXX1")
    assert str(info.value) == "Ticker 'XXXX1' não encontrado ou sem demonstrativos anuais publicados pelo yfinance."


def test_piotroski_calcula_a_partir_dos_demonstrativos_normalizando_o_ticker():
    yf = FakeYFinance(demonstrativos=_demonstrativos_saudaveis())

    resultado = _servico(yfinance=yf).obter_piotroski("wege3")

    assert resultado.ticker == "WEGE3"
    assert resultado.pontuacao == 9
    assert resultado.interpretacao == "Excelente (7 a 9)"
    assert yf.chamadas == [("buscar_demonstrativos", "WEGE3")]


def _trimestres_com_prejuizo_no_ultimo():
    return HistoricoTrimestral(
        ticker="PETR4",
        moeda="BRL",
        trimestres=[
            TrimestreLucro(data_fim=date(2026, 9, 30), lucro_liquido=-15.0),
            TrimestreLucro(data_fim=date(2026, 6, 30), lucro_liquido=10.0),
        ],
        fonte="YFinance",
    )


def _trimestres_sem_sinais():
    return HistoricoTrimestral(
        ticker="PETR4",
        moeda="BRL",
        trimestres=[
            TrimestreLucro(data_fim=date(2026, 9, 30), lucro_liquido=100.0),
            TrimestreLucro(data_fim=date(2025, 9, 30), lucro_liquido=95.0),
        ],
        fonte="YFinance",
    )


def _demonstrativos_fracos():
    atual = {
        "Net Income": -10.0, "Operating Cash Flow": -5.0, "Total Assets": 900.0,
        "Current Liabilities": 400.0, "Current Assets": 500.0, "Ordinary Shares Number": 60.0,
        "Total Revenue": 900.0, "Cost Of Revenue": 700.0,
    }
    anterior = {
        "Net Income": 80.0, "Operating Cash Flow": 90.0, "Total Assets": 1000.0,
        "Current Liabilities": 350.0, "Current Assets": 600.0, "Ordinary Shares Number": 50.0,
        "Total Revenue": 900.0, "Cost Of Revenue": 600.0,
    }
    return DemonstrativosAnuais(ticker="PETR4", moeda="BRL", atual=atual, anterior=anterior, fonte="YFinance")


def test_prejuizo_no_ultimo_trimestre_vira_anomalia_de_severidade_alta():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      trimestral=_trimestres_com_prejuizo_no_ultimo())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.possui_anomalia is True
    assert resultado.severidade == "alta"
    assert resultado.sinais == ["prejuizo"]
    assert "prejuízo" in resultado.descricao
    assert "lucro_trimestral" in resultado.metricas_avaliadas


def test_fundamentos_normais_e_trimestral_sem_sinais_seguem_como_hoje():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      trimestral=_trimestres_sem_sinais())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.possui_anomalia is False
    assert resultado.sinais == []
    assert resultado.severidade == "baixa"
    assert resultado.avisos == []


def test_queda_de_lucro_e_media_e_nao_eleva_uma_anomalia_de_variacao_media():
    trimestral = HistoricoTrimestral(
        ticker="PETR4", moeda="BRL", fonte="YFinance",
        trimestres=[
            TrimestreLucro(data_fim=date(2026, 9, 30), lucro_liquido=60.0),
            TrimestreLucro(data_fim=date(2025, 9, 30), lucro_liquido=100.0),
        ],
    )
    yf = FakeYFinance(cotacao=_cotacao(variacao=6.0), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      trimestral=trimestral)

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=6.0)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.sinais == ["variacao_dia", "queda_lucro"]
    assert resultado.severidade == "media"


def test_roe_negativo_com_prejuizo_fica_com_a_severidade_maior():
    trimestral = _trimestres_com_prejuizo_no_ultimo()
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=-5.0),
                      trimestral=trimestral)

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.sinais == ["roe_negativo", "prejuizo"]
    assert resultado.severidade == "alta"


def test_piotroski_fraco_com_9_criterios_dispara_media():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      demonstrativos=_demonstrativos_fracos())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.sinais == ["piotroski_fraco"]
    assert resultado.severidade == "media"
    assert "piotroski" in resultado.metricas_avaliadas
    assert "lucro_trimestral" not in resultado.metricas_avaliadas


def test_piotroski_saudavel_nao_dispara_e_entra_nas_metricas_avaliadas():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      demonstrativos=_demonstrativos_saudaveis())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.sinais == []
    assert resultado.severidade == "baixa"
    assert "piotroski" in resultado.metricas_avaliadas


def test_trimestral_com_falha_mantem_as_regras_antigas_e_registra_um_aviso():
    erro = FonteIndisponivelError("yfinance", causa="timeout", retryable=True)
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=-3.0, lpa=None, roe=None),
                      erro_trimestral=erro)

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.sinais == ["pl_negativo"]
    assert resultado.severidade == "alta"
    assert len(resultado.avisos) == 1
    assert resultado.avisos[0].fonte == "yfinance"
    assert resultado.avisos[0].causa == "timeout"
    assert resultado.avisos[0].retryable is True
    assert "lucro_trimestral" not in resultado.metricas_avaliadas


def test_trimestral_sem_dado_pula_a_regra_sem_aviso():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      trimestral=None)

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.avisos == []
    assert "lucro_trimestral" not in resultado.metricas_avaliadas
    assert resultado.metricas_avaliadas == ["variacao_dia_pct", "preco_sobre_lucro", "roe_pct"]


def test_demonstrativos_com_falha_geram_aviso_e_mantem_o_resto():
    erro = FonteIndisponivelError("yfinance", causa="http_5xx", retryable=True)
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=-3.0, lpa=None, roe=None),
                      erro_demonstrativos=erro)

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.sinais == ["pl_negativo"]
    assert [aviso.causa for aviso in resultado.avisos] == ["http_5xx"]


def test_trimestral_e_demonstrativos_com_falha_geram_dois_avisos():
    erro_trimestral = FonteIndisponivelError("yfinance", causa="timeout", retryable=True)
    erro_demonstrativos = FonteIndisponivelError("yfinance", causa="http_5xx", retryable=True)
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      erro_trimestral=erro_trimestral, erro_demonstrativos=erro_demonstrativos)

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.sinais == []
    assert len(resultado.avisos) == 2


def test_cotacao_falhando_mantem_o_prejuizo_do_trimestre_e_vira_aviso():
    erro_brapi = FonteIndisponivelError("Brapi", causa="timeout", retryable=True)
    erro_yf = FonteIndisponivelError("yfinance", causa="http_5xx", retryable=True)
    yf = FakeYFinance(erro_cotacao=erro_yf, indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      trimestral=_trimestres_com_prejuizo_no_ultimo())

    resultado = _servico(brapi=FakeBrapi(erro=erro_brapi), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.possui_anomalia is True
    assert resultado.sinais == ["prejuizo"]
    assert len(resultado.avisos) == 1
    assert resultado.avisos[0].fonte == "Brapi e yfinance"
    assert resultado.avisos[0].retryable is True
    assert "variacao_dia_pct" not in resultado.metricas_avaliadas
    assert "lucro_trimestral" in resultado.metricas_avaliadas


def test_multiplos_falhando_mantem_o_prejuizo_e_a_variacao_do_dia():
    erro = FonteIndisponivelError("yfinance", causa="timeout", retryable=True)
    yf = FakeYFinance(cotacao=_cotacao(variacao=6.0), erro_indicadores=erro,
                      trimestral=_trimestres_com_prejuizo_no_ultimo())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=6.0)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.possui_anomalia is True
    assert resultado.sinais == ["variacao_dia", "prejuizo"]
    assert resultado.severidade == "alta"
    assert [aviso.causa for aviso in resultado.avisos] == ["timeout"]
    assert resultado.metricas_avaliadas == ["variacao_dia_pct", "lucro_trimestral"]


def test_multiplos_falhando_nao_acusa_pl_nem_roe():
    erro = FonteIndisponivelError("yfinance", causa="timeout", retryable=True)
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), erro_indicadores=erro, trimestral=_trimestres_sem_sinais())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.possui_anomalia is False
    assert "pl_negativo" not in resultado.sinais
    assert "roe_negativo" not in resultado.sinais
    assert "preco_sobre_lucro" not in resultado.metricas_avaliadas
    assert "roe_pct" not in resultado.metricas_avaliadas


def test_tudo_falhando_levanta_o_erro_da_cotacao_como_hoje():
    erro_brapi = FonteIndisponivelError("Brapi", causa="timeout", retryable=True)
    erro_yf = FonteIndisponivelError("yfinance", causa="http_5xx", retryable=True)
    erro_fonte = FonteIndisponivelError("yfinance", causa="timeout", retryable=True)
    yf = FakeYFinance(erro_cotacao=erro_yf, erro_indicadores=erro_fonte, erro_trimestral=erro_fonte,
                      erro_demonstrativos=erro_fonte)

    with pytest.raises(FonteIndisponivelError) as info:
        _servico(brapi=FakeBrapi(erro=erro_brapi), yfinance=yf).detectar_anomalias("PETR4")

    assert info.value.fonte == "Brapi e yfinance"
    assert info.value.retryable is True


def test_cotacao_e_multiplos_falhando_sem_trimestral_nem_demonstrativos_levanta_o_erro_da_cotacao():
    erro_brapi = FonteIndisponivelError("Brapi", causa="timeout", retryable=True)
    erro_yf = FonteIndisponivelError("yfinance", causa="http_5xx", retryable=True)
    erro_fonte = FonteIndisponivelError("yfinance", causa="timeout", retryable=True)
    yf = FakeYFinance(erro_cotacao=erro_yf, erro_indicadores=erro_fonte, trimestral=None,
                      erro_demonstrativos=erro_fonte)

    with pytest.raises(FonteIndisponivelError) as info:
        _servico(brapi=FakeBrapi(erro=erro_brapi), yfinance=yf).detectar_anomalias("PETR4")

    assert info.value.fonte == "Brapi e yfinance"


def test_com_todas_as_fontes_respondendo_nao_ha_aviso_e_todas_as_regras_entram():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      trimestral=_trimestres_sem_sinais(), demonstrativos=_demonstrativos_saudaveis())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.avisos == []
    assert resultado.metricas_avaliadas == [
        "variacao_dia_pct", "preco_sobre_lucro", "roe_pct", "lucro_trimestral", "piotroski",
    ]


def _demonstrativos_de_banco_parcial():
    atual = {"Net Income": 10.0, "Operating Cash Flow": 5.0, "Total Assets": 900.0,
             "Current Liabilities": 400.0, "Total Revenue": 900.0}
    anterior = {"Net Income": 80.0, "Operating Cash Flow": 90.0, "Total Assets": 1000.0,
                "Current Liabilities": 350.0, "Total Revenue": 900.0}
    return DemonstrativosAnuais(ticker="ITUB4", moeda="BRL", atual=atual, anterior=anterior, fonte="YFinance")


def test_piotroski_parcial_de_banco_nao_acusa_e_nao_entra_nas_metricas_avaliadas():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      demonstrativos=_demonstrativos_de_banco_parcial())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("ITUB4")

    assert resultado.sinais == []
    assert resultado.severidade == "baixa"
    assert "piotroski" not in resultado.metricas_avaliadas


def test_piotroski_com_9_criterios_e_nota_acima_de_3_entra_nas_metricas_sem_sinal():
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      demonstrativos=_demonstrativos_saudaveis())

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert "piotroski" in resultado.metricas_avaliadas
    assert "piotroski_fraco" not in resultado.sinais


class FakeBrapiPerfil:
    """Cliente da Brapi para o perfil: devolve o perfil e os pares configurados, ou levanta."""

    def __init__(self, perfil=None, pares=None, erro_pares=None):
        self.perfil = perfil
        self.pares = pares
        self.erro_pares = erro_pares
        self.chamadas = []

    def buscar_perfil(self, ticker):
        self.chamadas.append(("buscar_perfil", ticker))
        return self.perfil

    def buscar_pares(self, ticker, limite=5):
        self.chamadas.append(("buscar_pares", ticker))
        if self.erro_pares:
            raise self.erro_pares
        return self.pares


def _perfil(ticker="WEGE3"):
    return PerfilEmpresa(ticker=ticker, nome="WEG S.A.", setor="Bens Industriais",
                         subsetor="Máquinas", fonte="Brapi")


def _pares(ticker="WEGE3"):
    return ParesDoSetor(setor="Producer Manufacturing", posicao=1, total=2,
                        pares=[ParDoSetor(ticker=ticker, nome="WEG S.A.", valor_mercado=80.0)])


def test_obter_perfil_anexa_pares():
    brapi = FakeBrapiPerfil(perfil=_perfil(), pares=_pares())
    servico = MarketService(brapi_client=brapi, yfinance_client=FakeYFinance())

    perfil, avisos = servico.obter_perfil("WEGE3")

    assert perfil.pares.posicao == 1
    assert perfil.pares.pares[0].ticker == "WEGE3"
    assert avisos == []


def test_obter_perfil_sem_pares_vira_aviso_e_pares_none():
    erro = FonteIndisponivelError("Brapi", "http_5xx", True, "lista do setor")
    brapi = FakeBrapiPerfil(perfil=_perfil(), erro_pares=erro)
    servico = MarketService(brapi_client=brapi, yfinance_client=FakeYFinance())

    perfil, avisos = servico.obter_perfil("WEGE3")

    assert perfil.pares is None
    assert perfil.nome == "WEG S.A."
    assert len(avisos) == 1
    assert avisos[0].fonte == "Brapi"
    assert avisos[0].causa == "http_5xx"
    assert avisos[0].retryable is True


def test_obter_perfil_setor_sem_lista_vira_aviso_sem_erro():
    brapi = FakeBrapiPerfil(perfil=_perfil(), pares=None)
    servico = MarketService(brapi_client=brapi, yfinance_client=FakeYFinance())

    perfil, avisos = servico.obter_perfil("WEGE3")

    assert perfil.pares is None
    assert len(avisos) == 1
    assert avisos[0].causa == "sem_pares"
    assert avisos[0].retryable is False


def test_obter_perfil_normaliza_ticker_antes_da_brapi():
    brapi = FakeBrapiPerfil(perfil=_perfil(), pares=_pares())
    servico = MarketService(brapi_client=brapi, yfinance_client=FakeYFinance())

    servico.obter_perfil("wege3.sa")

    assert brapi.chamadas == [("buscar_perfil", "WEGE3"), ("buscar_pares", "WEGE3")]


def test_obter_perfil_sem_resultado_da_brapi_vira_ticker_nao_encontrado():
    brapi = FakeBrapiPerfil(perfil=None)
    servico = MarketService(brapi_client=brapi, yfinance_client=FakeYFinance())

    with pytest.raises(TickerNaoEncontradoError):
        servico.obter_perfil("XYZW3")


def test_obter_perfil_com_ticker_vazio_e_parametro_invalido():
    servico = MarketService(brapi_client=FakeBrapiPerfil(), yfinance_client=FakeYFinance())

    with pytest.raises(ParametroInvalidoError):
        servico.obter_perfil("  .SA ")


def _trimestres_prejuizo_e_queda():
    return HistoricoTrimestral(
        ticker="PETR4",
        moeda="BRL",
        trimestres=[
            TrimestreLucro(data_fim=date(2026, 9, 30), lucro_liquido=-15.0),
            TrimestreLucro(data_fim=date(2025, 9, 30), lucro_liquido=100.0),
        ],
        fonte="YFinance",
    )


def test_detectar_anomalias_traz_um_detalhe_por_sinal():
    trimestral = _trimestres_prejuizo_e_queda()
    yf = FakeYFinance(cotacao=_cotacao(variacao=0.5), indicadores=_indicadores(pl=10.0, lpa=4.0, roe=15.0),
                      trimestral=trimestral)

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=0.5)), yfinance=yf).detectar_anomalias("PETR4")

    assert resultado.sinais == ["prejuizo", "queda_lucro"]
    assert [(d.tipo, d.descricao) for d in resultado.detalhes] == sinais_trimestrais(trimestral.trimestres)
    assert [d.tipo for d in resultado.detalhes] == resultado.sinais
    assert resultado.descricao == "; ".join(d.descricao for d in resultado.detalhes)


def test_detalhes_de_variacao_pl_e_roe_trazem_o_texto_da_descricao():
    yf = FakeYFinance(cotacao=_cotacao(variacao=6.0), indicadores=_indicadores(pl=-3.0, lpa=None, roe=-5.0))

    resultado = _servico(brapi=FakeBrapi(cotacao=_cotacao(variacao=6.0)), yfinance=yf).detectar_anomalias("PETR4")

    assert [d.tipo for d in resultado.detalhes] == ["variacao_dia", "pl_negativo", "roe_negativo"]
    assert resultado.descricao == "; ".join(d.descricao for d in resultado.detalhes)
    assert "6.00%" in resultado.detalhes[0].descricao
