import pytest

from mcp_server_b3.core.calculos import divida_liquida_sobre_ebitda


@pytest.mark.parametrize(
    "divida, caixa, ebitda, esperado",
    [
        (100, 40, 30, 2.0),
        (100, None, 30, None),
        (None, 40, 30, None),
        (100, 40, None, None),
        (100, 40, 0, None),
        (100, 40, -5, None),
        (50, 80, 30, -1.0),
        (100, 40, 70, 0.86),
    ],
)
def test_divida_liquida_sobre_ebitda(divida, caixa, ebitda, esperado):
    assert divida_liquida_sobre_ebitda(divida, caixa, ebitda) == esperado


@pytest.mark.parametrize(
    "setor, esperado",
    [
        ("Financial Services", None),
        ("Industrials", 2.0),
        (None, 2.0),
    ],
)
def test_setor_financeiro_devolve_none(setor, esperado):
    assert divida_liquida_sobre_ebitda(100, 40, 30, setor) == esperado
