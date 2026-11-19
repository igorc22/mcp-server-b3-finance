class B3MCPError(Exception):
    """Base de todos os erros do servidor."""
    tipo: str = "erro_interno"
    retryable: bool = False


class TickerNaoEncontradoError(B3MCPError):
    """Ticker sem dado em nenhuma fonte (cotação, trimestres ou demonstrativos)."""
    tipo = "ticker_nao_encontrado"
    retryable = False

    def __init__(self, ticker: str, mensagem: str | None = None):
        super().__init__(mensagem or f"Ticker '{ticker}' não encontrado ou sem cotações disponíveis.")
        self.ticker = ticker


class FonteIndisponivelError(B3MCPError):
    """A fonte de dados não respondeu (erro ou timeout)."""
    tipo = "fonte_indisponivel"

    def __init__(self, fonte: str, causa: str = "desconhecido",
                 retryable: bool = False, detalhe: str = ""):
        msg = f"A fonte '{fonte}' está indisponível ({causa})."
        if detalhe:
            msg += f" {detalhe}."
        msg += " Vale tentar de novo." if retryable else " Tentar de novo não adianta."
        super().__init__(msg)
        self.fonte = fonte
        self.causa = causa
        self.retryable = retryable
        self.detalhe = detalhe


class ParametroInvalidoError(B3MCPError):
    """Argumento inválido numa tool."""
    tipo = "parametro_invalido"
    retryable = False

    def __init__(self, parametro: str, motivo: str):
        super().__init__(f"Parâmetro '{parametro}' inválido: {motivo}.")
        self.parametro = parametro


class DadosInsuficientesError(B3MCPError):
    """Há dados, mas não em quantidade suficiente para o cálculo."""
    tipo = "dados_insuficientes"
    retryable = False

    def __init__(self, assunto: str, minimo: int, encontrado: int):
        super().__init__(
            f"Dados insuficientes: são necessários {minimo} {assunto}, mas há {encontrado}. "
            f"Faltam {minimo - encontrado}."
        )
        self.assunto = assunto
        self.minimo = minimo
        self.encontrado = encontrado
