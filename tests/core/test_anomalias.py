from datetime import date

from mcp_server_b3.core.anomalias import (
    sinais_trimestrais,
    sinal_piotroski,
)
from mcp_server_b3.core.models import (
    CriterioPiotroski,
    ResultadoPiotroski,
    TrimestreLucro,
)


def _trimestre(data_fim, lucro):
    return TrimestreLucro(data_fim=data_fim, lucro_liquido=lucro)


def _tipos(sinais):
    return [tipo for tipo, _ in sinais]


def _piotroski(pontuacao, avaliados):
    criterios = [CriterioPiotroski(nome=f"c{i}", passou=i < pontuacao, detalhe="") for i in range(avaliados)]
    return ResultadoPiotroski(
        ticker="WEGE3",
        pontuacao=pontuacao,
        criterios_avaliados=avaliados,
        interpretacao="teste",
        criterios=criterios,
    )


def test_prejuizo_no_ultimo_trimestre_dispara_prejuizo():
    trimestres = [_trimestre(date(2026, 9, 30), -15.0), _trimestre(date(2026, 6, 30), 10.0)]

    sinais = sinais_trimestrais(trimestres)

    assert _tipos(sinais) == ["prejuizo"]
    assert "prejuízo" in sinais[0][1]
    assert "30/09/2026" in sinais[0][1]


def test_lucro_caiu_40_por_cento_contra_o_mesmo_trimestre_do_ano_anterior_dispara_queda():
    trimestres = [_trimestre(date(2026, 9, 30), 60.0), _trimestre(date(2025, 9, 30), 100.0)]

    assert _tipos(sinais_trimestrais(trimestres)) == ["queda_lucro"]


def test_queda_de_exatos_30_por_cento_nao_dispara_porque_a_comparacao_e_estrita():
    trimestres = [_trimestre(date(2026, 9, 30), 70.0), _trimestre(date(2025, 9, 30), 100.0)]

    assert sinais_trimestrais(trimestres) == []


def test_lucro_anterior_zero_ou_negativo_pula_a_regra_de_queda():
    for lucro_anterior in (0.0, -40.0):
        trimestres = [_trimestre(date(2026, 9, 30), 5.0), _trimestre(date(2025, 9, 30), lucro_anterior)]

        assert sinais_trimestrais(trimestres) == []


def test_lucro_anterior_none_pula_a_regra_de_queda():
    trimestres = [_trimestre(date(2026, 9, 30), 5.0), _trimestre(date(2025, 9, 30), None)]

    assert sinais_trimestrais(trimestres) == []


def test_buraco_de_trimestre_nao_compara_com_o_trimestre_errado():
    # 2025-09-30 ausente: 2025-06-30 está a 457 dias, não a 365, e não pode servir de comparação
    trimestres = [
        _trimestre(date(2026, 9, 30), 50.0),
        _trimestre(date(2026, 6, 30), 90.0),
        _trimestre(date(2026, 3, 31), 90.0),
        _trimestre(date(2025, 12, 31), 90.0),
        _trimestre(date(2025, 6, 30), 100.0),
    ]

    assert sinais_trimestrais(trimestres) == []


def test_buraco_de_trimestre_com_o_ano_anterior_presente_dispara_a_queda():
    trimestres = [
        _trimestre(date(2026, 9, 30), 50.0),
        _trimestre(date(2026, 6, 30), 90.0),
        _trimestre(date(2025, 9, 30), 100.0),
        _trimestre(date(2025, 6, 30), 100.0),
    ]

    assert _tipos(sinais_trimestrais(trimestres)) == ["queda_lucro"]


def test_ano_anterior_casa_dentro_da_janela_de_20_dias():
    trimestres = [_trimestre(date(2026, 9, 30), 50.0), _trimestre(date(2025, 9, 15), 100.0)]

    assert _tipos(sinais_trimestrais(trimestres)) == ["queda_lucro"]


def test_lucro_mais_recente_none_devolve_lista_vazia():
    trimestres = [_trimestre(date(2026, 9, 30), None), _trimestre(date(2025, 9, 30), 100.0)]

    assert sinais_trimestrais(trimestres) == []


def test_prejuizo_e_queda_podem_disparar_juntos():
    trimestres = [_trimestre(date(2026, 9, 30), -10.0), _trimestre(date(2025, 9, 30), 100.0)]

    assert _tipos(sinais_trimestrais(trimestres)) == ["prejuizo", "queda_lucro"]


def test_piotroski_com_9_avaliados_e_pontuacao_3_dispara():
    sinal = sinal_piotroski(_piotroski(pontuacao=3, avaliados=9))

    assert sinal is not None
    assert sinal[0] == "piotroski_fraco"
    assert "3/9" in sinal[1]


def test_piotroski_com_9_avaliados_e_pontuacao_5_nao_dispara():
    assert sinal_piotroski(_piotroski(pontuacao=5, avaliados=9)) is None


def test_piotroski_de_banco_com_criterios_parciais_nao_dispara_mesmo_com_nota_baixa():
    assert sinal_piotroski(_piotroski(pontuacao=2, avaliados=6)) is None
