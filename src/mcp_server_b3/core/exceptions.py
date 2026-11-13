class B3MCPError(Exception):
    """Exceção base para erros no servidor MCP B3."""
    pass


class TickerNaoEncontradoError(B3MCPError):
    """Lançada quando um ticker não é reconhecido ou não possui dados."""
    def __init__(self, ticker: str):
        super().__init__(f"Ticker '{ticker}' não encontrado ou sem cotações disponíveis.")
        self.ticker = ticker


class FonteIndisponivelError(B3MCPError):
    """Lançada quando todas as fontes de dados falham ou dão timeout."""
    def __init__(self, fonte: str, motivo: str = ""):
        msg = f"A fonte de dados '{fonte}' está indisponível."
        if motivo:
            msg += f" Motivo: {motivo}"
        super().__init__(msg)
        self.fonte = fonte


class ParametroInvalidoError(B3MCPError):
    """Lançada quando parâmetros da ferramenta são inválidos."""
    pass
