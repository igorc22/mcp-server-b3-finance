import pytest

from mcp_server_b3.core.piotroski import calcular_piotroski


def _saudavel():
    atual = {
        "Net Income": 100.0,
        "Operating Cash Flow": 150.0,
        "Total Assets": 1000.0,
        "Current Liabilities": 300.0,
        "Current Assets": 600.0,
        "Ordinary Shares Number": 50.0,
        "Total Revenue": 1000.0,
        "Cost Of Revenue": 600.0,
    }
    anterior = {
        "Net Income": 80.0,
        "Operating Cash Flow": 90.0,
        "Total Assets": 900.0,
        "Current Liabilities": 350.0,
        "Current Assets": 500.0,
        "Ordinary Shares Number": 50.0,
        "Total Revenue": 900.0,
        "Cost Of Revenue": 600.0,
    }
    return atual, anterior


def _passou(resultado):
    return [c.passou for c in resultado.criterios]


def test_empresa_saudavel_pontua_9_e_fica_excelente():
    resultado = calcular_piotroski("WEGE3", *_saudavel())

    assert resultado.pontuacao == 9
    assert resultado.criterios_avaliados == 9
    assert resultado.interpretacao == "Excelente (7 a 9)"
    assert _passou(resultado) == [True] * 9


def test_empresa_fraca_pontua_no_maximo_3_e_fica_fraca():
    atual = {
        "Net Income": -10.0,
        "Operating Cash Flow": -5.0,
        "Total Assets": 800.0,
        "Current Liabilities": 400.0,
        "Current Assets": 400.0,
        "Ordinary Shares Number": 60.0,
        "Total Revenue": 1000.0,
        "Cost Of Revenue": 700.0,
    }
    _, anterior = _saudavel()

    resultado = calcular_piotroski("XXXX3", atual, anterior)

    assert resultado.pontuacao <= 3
    assert resultado.criterios_avaliados == 9
    assert resultado.interpretacao == "Fraco (0 a 3)"


def test_empresa_mediana_fica_na_faixa_bom():
    atual, anterior = _saudavel()
    atual["Net Income"] = 70.0
    atual["Operating Cash Flow"] = 60.0
    atual["Total Assets"] = 800.0
    atual["Ordinary Shares Number"] = 60.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, False, False, False, True, True, False, True]
    assert resultado.pontuacao == 5
    assert resultado.interpretacao == "Bom (4 a 6)"


def test_lucro_negativo_inverte_o_criterio_1_isolado():
    atual, anterior = _saudavel()
    atual["Net Income"] = -10.0
    anterior["Net Income"] = -20.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [False, True, True, True, True, True, True, True, True]
    assert resultado.pontuacao == 8


def test_fluxo_operacional_negativo_inverte_o_criterio_2_junto_com_o_1():
    # OCF negativo só inverte o critério 2 se o lucro também for negativo: o critério 4 (OCF > NI) segue valendo
    atual, anterior = _saudavel()
    atual["Operating Cash Flow"] = -5.0
    atual["Net Income"] = -10.0
    anterior["Net Income"] = -20.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [False, False, True, True, True, True, True, True, True]
    assert resultado.pontuacao == 7


def test_lucro_abaixo_do_ano_anterior_inverte_o_criterio_3_isolado():
    atual, anterior = _saudavel()
    atual["Net Income"] = 70.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, False, True, True, True, True, True, True]
    assert resultado.pontuacao == 8


def test_caixa_abaixo_do_lucro_inverte_o_criterio_4_isolado():
    atual, anterior = _saudavel()
    atual["Operating Cash Flow"] = 90.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, True, False, True, True, True, True, True]
    assert resultado.pontuacao == 8


def test_ativo_total_que_cai_inverte_o_criterio_5_isolado():
    atual, anterior = _saudavel()
    atual["Total Assets"] = 800.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, True, True, False, True, True, True, True]
    assert resultado.pontuacao == 8


def test_passivo_circulante_que_sobe_inverte_o_criterio_6_isolado():
    atual, anterior = _saudavel()
    atual["Current Liabilities"] = 400.0
    atual["Current Assets"] = 700.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, True, True, True, False, True, True, True]
    assert resultado.pontuacao == 8


def test_current_ratio_que_cai_inverte_o_criterio_7_isolado():
    atual, anterior = _saudavel()
    atual["Current Assets"] = 400.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, True, True, True, True, False, True, True]
    assert resultado.pontuacao == 8


def test_diluicao_inverte_o_criterio_8_isolado():
    atual, anterior = _saudavel()
    atual["Ordinary Shares Number"] = 60.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, True, True, True, True, True, False, True]
    assert resultado.pontuacao == 8


def test_margem_bruta_que_cai_inverte_o_criterio_9_isolado():
    atual, anterior = _saudavel()
    atual["Cost Of Revenue"] = 700.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, True, True, True, True, True, True, False]
    assert resultado.pontuacao == 8


def test_perfil_de_banco_sem_current_assets_liabilities_e_cost_fica_parcial():
    atual, anterior = _saudavel()
    for dados in (atual, anterior):
        for chave in ("Current Assets", "Current Liabilities", "Cost Of Revenue"):
            del dados[chave]

    resultado = calcular_piotroski("ITUB4", atual, anterior)

    assert _passou(resultado) == [True, True, True, True, True, None, None, True, None]
    assert resultado.criterios_avaliados == 6
    assert resultado.pontuacao == 6
    assert resultado.interpretacao == "Parcial: 6 de 9 critérios avaliados"


def test_criterio_sem_dado_diz_o_que_faltou():
    atual, anterior = _saudavel()
    del atual["Current Assets"]

    resultado = calcular_piotroski("ITUB4", atual, anterior)

    criterio = resultado.criterios[6]
    assert criterio.passou is None
    assert "Current Assets" in criterio.detalhe


def test_sem_ano_anterior_so_os_criterios_do_ano_atual_ficam_avaliados():
    atual, _ = _saudavel()
    anterior = {chave: None for chave in atual}

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert _passou(resultado) == [True, True, None, True, None, None, None, None, None]
    assert resultado.criterios_avaliados == 3
    assert resultado.interpretacao == "Parcial: 3 de 9 critérios avaliados"


def test_receita_zero_no_ano_anterior_nao_avalia_a_margem():
    atual, anterior = _saudavel()
    anterior["Total Revenue"] = 0.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert resultado.criterios[8].passou is None


@pytest.mark.parametrize(("chave", "indice"), [("Total Assets", 4), ("Current Liabilities", 5)])
def test_valor_nao_positivo_no_ano_anterior_nao_avalia_o_criterio(chave, indice):
    atual, anterior = _saudavel()
    anterior[chave] = 0.0

    resultado = calcular_piotroski("WEGE3", atual, anterior)

    assert resultado.criterios[indice].passou is None
