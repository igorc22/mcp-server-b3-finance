from mcp_server_b3.core.formatting import (
    formatar_moeda_br,
    formatar_pct_br,
    sanitizar_ticker,
)


def test_sanitizar_ticker():
    assert sanitizar_ticker("petr4") == "PETR4"
    assert sanitizar_ticker("vale3.sa") == "VALE3"
    assert sanitizar_ticker("  itub4.SA  ") == "ITUB4"
    assert sanitizar_ticker("") == ""


def test_formatar_moeda_br():
    assert formatar_moeda_br(1250.50) == "R$ 1.250,50"
    assert formatar_moeda_br(10.0) == "R$ 10,00"
    assert formatar_moeda_br(None) == "N/A"


def test_formatar_pct_br():
    assert formatar_pct_br(12.34) == "12,34%"
    assert formatar_pct_br(-5.2) == "-5,20%"
    assert formatar_pct_br(None) == "N/A"
