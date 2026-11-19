from mcp_server_b3.core.exceptions import (
    DadosInsuficientesError,
    FonteIndisponivelError,
    ParametroInvalidoError,
    TickerNaoEncontradoError,
)


def test_fonte_indisponivel_retryable_na_mensagem():
    e = FonteIndisponivelError("Brapi", causa="timeout", retryable=True)
    assert e.tipo == "fonte_indisponivel" and e.retryable is True
    assert "Brapi" in str(e) and "timeout" in str(e) and "Vale tentar de novo." in str(e)


def test_fonte_indisponivel_nao_retryable():
    e = FonteIndisponivelError("Brapi", causa="autenticacao")
    assert e.retryable is False and "Tentar de novo não adianta." in str(e)


def test_ticker_nao_encontrado_nao_e_retryable():
    e = TickerNaoEncontradoError("XXXX1")
    assert e.tipo == "ticker_nao_encontrado" and e.retryable is False and "XXXX1" in str(e)


def test_ticker_nao_encontrado_mantem_a_mensagem_padrao():
    assert str(TickerNaoEncontradoError("PETR4")) == "Ticker 'PETR4' não encontrado ou sem cotações disponíveis."


def test_ticker_nao_encontrado_aceita_mensagem_propria():
    e = TickerNaoEncontradoError("PETR4", mensagem="Ticker 'PETR4' não encontrado ou sem trimestres publicados pelo yfinance.")
    assert str(e) == "Ticker 'PETR4' não encontrado ou sem trimestres publicados pelo yfinance."
    assert e.ticker == "PETR4"


def test_parametro_invalido():
    e = ParametroInvalidoError("periodo", "use 5d, 1mo ou 1y")
    assert e.tipo == "parametro_invalido" and e.parametro == "periodo"
    assert "periodo" in str(e) and "1mo" in str(e)


def test_dados_insuficientes_informa_minimo_e_encontrado():
    e = DadosInsuficientesError("x", 30, 12)
    assert e.tipo == "dados_insuficientes" and e.retryable is False
    assert "30" in str(e) and "12" in str(e)
    assert "Faltam 18" in str(e)
