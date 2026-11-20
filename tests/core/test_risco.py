import statistics
from datetime import date, timedelta
from math import sqrt

import pytest

from mcp_server_b3.core.exceptions import DadosInsuficientesError
from mcp_server_b3.core.risco import calcular_metricas

PADRAO_IBOV = [0.01, -0.004, 0.002, -0.008, 0.013, 0.0, -0.002, 0.006, -0.011, 0.004]


def _datas(quantidade: int) -> list[date]:
    inicio = date(2026, 1, 1)
    return [inicio + timedelta(days=i) for i in range(quantidade)]


def _serie_de_precos(precos: list[float], datas: list[date] | None = None) -> dict[date, float]:
    datas = datas or _datas(len(precos))
    return dict(zip(datas, precos))


def _serie_de_retornos(retornos: list[float], base: float = 100.0) -> dict[date, float]:
    precos = [base]
    for r in retornos:
        precos.append(precos[-1] * (1 + r))
    return _serie_de_precos(precos)


def _retornos_ibov(quantidade: int) -> list[float]:
    return [PADRAO_IBOV[i % len(PADRAO_IBOV)] for i in range(quantidade)]


def test_identica_ao_ibov_tem_beta_1_e_alpha_zero():
    ibov = _serie_de_retornos(_retornos_ibov(50))
    acao = dict(ibov)

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["beta"] == 1.0
    assert m["alpha_anual_pct"] == 0.0


def test_serie_que_dobra_os_retornos_do_ibov_tem_beta_2():
    retornos = _retornos_ibov(50)
    ibov = _serie_de_retornos(retornos)
    acao = _serie_de_retornos([2 * r for r in retornos])

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["beta"] == pytest.approx(2.0, abs=1e-9)


def test_serie_so_de_altas_tem_drawdown_zero():
    ibov = _serie_de_retornos(_retornos_ibov(50))
    acao = _serie_de_precos([100.0 + i for i in range(51)])

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["max_drawdown_pct"] == 0.0


def test_queda_de_metade_do_pico_tem_drawdown_menos_50():
    ibov = _serie_de_retornos(_retornos_ibov(50))
    subida = [100.0 + 5 * i for i in range(21)]
    queda = [200.0 - 10 * i for i in range(1, 11)]
    alta = [100.0 + i for i in range(1, 20)]
    acao = _serie_de_precos(subida + queda + alta)

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["max_drawdown_pct"] == -50.0


def test_var_95_bate_com_o_percentil_5_inclusivo_calculado_a_mao():
    retornos = [(i - 25) * 0.002 for i in range(50)]
    ibov = _serie_de_retornos(_retornos_ibov(50))
    acao = _serie_de_retornos(retornos)

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    menores = sorted(retornos)
    esperado = menores[2] + 0.45 * (menores[3] - menores[2])
    assert m["var_95_diario_pct"] == round(esperado * 100, 2) == -4.51


def test_sem_selic_sharpe_sortino_e_alpha_ficam_none():
    ibov = _serie_de_retornos(_retornos_ibov(50))
    acao = _serie_de_retornos([2 * r for r in _retornos_ibov(50)])

    m = calcular_metricas(acao, ibov, selic_aa=None)

    assert m["sharpe"] is None
    assert m["sortino"] is None
    assert m["alpha_anual_pct"] is None
    assert m["beta"] is not None
    assert m["max_drawdown_pct"] is not None
    assert m["var_95_diario_pct"] is not None


def _serie_de_referencia():
    retornos_ibov = [0.002] * 30 + [-0.001] * 20
    ibov = _serie_de_retornos(retornos_ibov)
    acao = _serie_de_retornos([2 * r for r in retornos_ibov])
    return acao, ibov


def test_sharpe_da_serie_de_referencia_com_valor_fixo():
    # valor calculado à parte: média 0,16%, desvio amostral 0,29692%, Selic 15% a.a. (diária 0,055476%)
    acao, ibov = _serie_de_referencia()

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["sharpe"] == 5.59


def test_alpha_com_acao_no_dobro_do_ibov_segue_o_capm():
    acao, ibov = _serie_de_referencia()
    media_acao, media_ibov = 0.0016, 0.0008
    ra = (1 + media_acao) ** 252 - 1
    ra_ibov = (1 + media_ibov) ** 252 - 1
    alpha = ra - (0.15 + 2 * (ra_ibov - 0.15))

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["beta"] == 2.0
    assert m["alpha_anual_pct"] == round(alpha * 100, 2) == 19.96


def test_sortino_usa_so_os_retornos_negativos():
    retornos = _retornos_ibov(50)
    ibov = _serie_de_retornos(retornos)
    acao = _serie_de_retornos(retornos)

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    negativos = [r for r in retornos if r < 0]
    rf_d = (1 + 0.15) ** (1 / 252) - 1
    esperado = (statistics.mean(retornos) - rf_d) / statistics.stdev(negativos) * sqrt(252)
    assert m["sortino"] == round(esperado, 2)


def test_menos_de_30_pregoes_alinhados_levanta_dados_insuficientes():
    ibov = _serie_de_retornos(_retornos_ibov(29))
    acao = dict(ibov)

    with pytest.raises(DadosInsuficientesError) as info:
        calcular_metricas(acao, ibov, selic_aa=0.15)

    assert "29" in str(info.value)
    assert info.value.minimo == 30
    assert info.value.encontrado == 29


def test_exatamente_30_pregoes_alinhados_calcula():
    ibov = _serie_de_retornos(_retornos_ibov(30))
    acao = dict(ibov)

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["beta"] == 1.0


def test_datas_fora_de_comum_sao_ignoradas():
    retornos = _retornos_ibov(50)
    ibov = _serie_de_retornos(retornos)
    acao = _serie_de_retornos(retornos)
    dia_extra = date(2025, 12, 31)
    acao_com_extra = {**acao, dia_extra: 999.0}

    base = calcular_metricas(acao, ibov, selic_aa=0.15)
    com_extra = calcular_metricas(acao_com_extra, ibov, selic_aa=0.15)

    assert com_extra["beta"] == base["beta"]
    assert com_extra["var_95_diario_pct"] == base["var_95_diario_pct"]


def test_queda_constante_de_1_por_cento_nao_tem_sharpe_nem_sortino():
    ibov = _serie_de_retornos(_retornos_ibov(60))
    acao = _serie_de_retornos([-0.01] * 60)

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["sharpe"] is None
    assert m["sortino"] is None


def test_ibov_quase_constante_nao_tem_beta_nem_alpha():
    # ruído de ponto flutuante na casa de 1e-13: a variância não é zero, mas é ruído
    ibov = _serie_de_precos([100.0 + (1e-13 if i % 2 else 0.0) for i in range(31)])
    acao = _serie_de_retornos(_retornos_ibov(30))

    m = calcular_metricas(acao, ibov, selic_aa=0.15)

    assert m["beta"] is None
    assert m["alpha_anual_pct"] is None
