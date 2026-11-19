import re


def sanitizar_ticker(ticker: str) -> str:
    """Ticker em maiúsculas, sem .SA e sem símbolos ('petr4' -> 'PETR4')."""
    if not ticker:
        return ""
    t = ticker.strip().upper()
    t = t.removesuffix(".SA")
    return re.sub(r"[^A-Z0-9]", "", t)


def formatar_moeda_br(valor: float | None, casas_decimais: int = 2) -> str:
    """Valor em reais no padrão brasileiro (1250.5 -> 'R$ 1.250,50'); 'N/A' se for None."""
    if valor is None:
        return "N/A"
    try:
        formatado = f"{valor:,.{casas_decimais}f}"
        formatado = formatado.replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {formatado}"
    except (TypeError, ValueError):
        return "N/A"


def formatar_pct_br(valor: float | None, casas_decimais: int = 2) -> str:
    """Percentual no padrão brasileiro (12.34 -> '12,34%'); 'N/A' se for None."""
    if valor is None:
        return "N/A"
    try:
        formatado = f"{valor:,.{casas_decimais}f}"
        formatado = formatado.replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{formatado}%"
    except (TypeError, ValueError):
        return "N/A"
