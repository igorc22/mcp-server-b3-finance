import json
from datetime import date, timedelta

import pytest

from mcp_server_b3.core.exceptions import (
    DadosInsuficientesError,
    FonteIndisponivelError,
    ParametroInvalidoError,
    TickerNaoEncontradoError,
)
from mcp_server_b3.core.logs import configurar_logs
from mcp_server_b3.core.models import Aviso, IndicadorMacro
from mcp_server_b3.services.risco_service import RiscoService

PADRAO = [0.01, -0.004, 0.002, -0.008, 0.013, 0.0, -0.002, 0.006, -0.011, 0.004]
SELIC = IndicadorMacro(nome="Taxa Selic Meta", codigo_bcb=432, valor=15.0, unidade="% a.a.", data_referencia="12/11/2026")


def _historico(retornos: list[float], multiplicador: float = 1.0) -> list[dict]:
    inicio = date(2026, 1, 1)
    preco = 100.0
    historico = [{"data": inicio.isoformat(), "fechamento": preco}]
    for i, r in enumerate(retornos, start=1):
        preco *= 1 + r * multiplicador
        historico.append({"data": (inicio + timedelta(days=i)).isoformat(), "fechamento": round(preco, 6)})
    return historico


class FakeYFinance:
    def __init__(self, historicos=None, erro_ibov=None):
        self.historicos = historicos or {}
        self.erro_ibov = erro_ibov
        self.chamadas = []

    def buscar_historico(self, ticker, periodo="1mo"):
        self.chamadas.append((ticker, periodo))
        if ticker == "^BVSP" and self.erro_ibov:
            raise self.erro_ibov
        return self.historicos.get(ticker, [])


class FakeBCB:
    def __init__(self, selic=None, erro=None):
        self.selic = selic
        self.erro = erro

    def consultar_indicador(self, chave):
        if self.erro:
            raise self.erro
        return self.selic


def _servico(acao=None, ibov=None, selic=SELIC, erro_selic=None, erro_ibov=None):
    yf = FakeYFinance(
        historicos={
            "PETR4": acao if acao is not None else _historico([2 * r for r in PADRAO] * 5),
            "^BVSP": ibov if ibov is not None else _historico(PADRAO * 5),
        },
        erro_ibov=erro_ibov,
    )
    bcb = FakeBCB(selic=selic, erro=erro_selic)
    return RiscoService(yfinance_client=yf, bcb_client=bcb), yf


def test_com_selic_preenche_percentuais_sem_avisos():
    servico, _ = _servico()

    metricas, avisos = servico.obter_metricas("petr4")

    assert metricas.ticker == "PETR4"
    assert metricas.selic_aa_pct == 15.0
    assert metricas.sharpe is not None
    assert metricas.alpha_anual_pct is not None
    assert metricas.beta == pytest.approx(2.0, abs=0.01)
    assert metricas.benchmark == "^BVSP"
    assert metricas.janela_pregoes == 50
    assert avisos == []


def test_busca_um_ano_da_acao_e_do_ibov_sem_sufixo_no_ibov():
    servico, yf = _servico()

    servico.obter_metricas("PETR4")

    assert ("PETR4", "1y") in yf.chamadas
    assert ("^BVSP", "1y") in yf.chamadas


def test_selic_fora_do_ar_devolve_metricas_parciais_e_aviso():
    falha = FonteIndisponivelError("Banco Central (SGS)", "timeout", True)
    servico, _ = _servico(erro_selic=falha)

    metricas, avisos = servico.obter_metricas("PETR4")

    assert metricas.selic_aa_pct is None
    assert metricas.sharpe is None
    assert metricas.sortino is None
    assert metricas.alpha_anual_pct is None
    assert metricas.beta is not None
    assert metricas.max_drawdown_pct is not None
    assert metricas.var_95_diario_pct is not None
    assert len(avisos) == 1
    assert isinstance(avisos[0], Aviso)
    assert avisos[0].fonte == "Banco Central (SGS)"
    assert avisos[0].causa == "timeout"


def test_ticker_vazio_levanta_parametro_invalido():
    servico, _ = _servico()
    with pytest.raises(ParametroInvalidoError):
        servico.obter_metricas("   ")


def test_historico_da_acao_vazio_levanta_ticker_nao_encontrado():
    servico, _ = _servico(acao=[])
    with pytest.raises(TickerNaoEncontradoError):
        servico.obter_metricas("XXXX1")


def test_historico_do_ibov_vazio_levanta_resposta_vazia_retryable():
    servico, _ = _servico(ibov=[])
    with pytest.raises(FonteIndisponivelError) as info:
        servico.obter_metricas("PETR4")
    assert info.value.fonte == "yfinance (^BVSP)"
    assert info.value.causa == "resposta_vazia"
    assert info.value.retryable is True


def test_acao_sem_nenhum_fechamento_valido_vira_ticker_nao_encontrado():
    sem_fechamento = [{"data": "2026-01-01", "fechamento": None}, {"data": "2026-01-02", "fechamento": None}]
    servico, _ = _servico(acao=sem_fechamento)
    with pytest.raises(TickerNaoEncontradoError):
        servico.obter_metricas("PETR4")


def test_falha_no_historico_do_ibov_propaga():
    erro = FonteIndisponivelError("yfinance", "timeout", True)
    servico, _ = _servico(erro_ibov=erro)
    with pytest.raises(FonteIndisponivelError) as info:
        servico.obter_metricas("PETR4")
    assert info.value.fonte == "yfinance"


def test_ibov_vazio_grava_linha_de_log_com_causa_e_retryable(capsys):
    configurar_logs()
    servico, _ = _servico(ibov=[])
    with pytest.raises(FonteIndisponivelError):
        servico.obter_metricas("PETR4")

    linhas = [json.loads(linha) for linha in capsys.readouterr().err.splitlines() if linha.strip()]
    erro = next(linha for linha in linhas if linha["evento"] == "erro")
    assert erro["causa"] == "resposta_vazia"
    assert erro["retryable"] is True
    assert erro["fonte"] == "yfinance (^BVSP)"
    assert erro["nivel"] == "WARNING"


def test_dados_insuficientes_nao_grava_log(capsys):
    configurar_logs()
    servico, _ = _servico(acao=_historico(PADRAO[:5]))
    with pytest.raises(DadosInsuficientesError):
        servico.obter_metricas("PETR4")

    assert capsys.readouterr().err == ""
