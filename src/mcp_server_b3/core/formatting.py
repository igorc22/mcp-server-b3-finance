import re
from typing import Optional


def sanitizar_ticker(ticker: str) -> str:
    """Sanitiza e padroniza o ticker da B3 (ex: 'petr4' -> 'PETR4')."""
    if not ticker:
        return ""
    t = ticker.strip().upper()
    # Remove sufixo .SA se fornecido por engano pelo usuário
    if t.endswith(".SA"):
        t = t[:-3]
    return re.sub(r"[^A-Z0-9]", "", t)


def formatar_moeda_br(valor: Optional[float], casas_decimais: int = 2) -> str:
    """Formata valor float no padrão monetário brasileiro (ex: 1250.5 -> 'R$ 1.250,50')."""
    if valor is None:
        return "N/A"
    try:
        formatado = f"{valor:,.{casas_decimais}f}"
        # Troca separadores americano -> brasileiro
        formatado = formatado.replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {formatado}"
    except (TypeError, ValueError):
        return "N/A"


def formatar_pct_br(valor: Optional[float], casas_decimais: int = 2) -> str:
    """Formata valor float no padrão percentual brasileiro (ex: 12.34 -> '12,34%')."""
    if valor is None:
        return "N/A"
    try:
        formatado = f"{valor:,.{casas_decimais}f}"
        formatado = formatado.replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{formatado}%"
    except (TypeError, ValueError):
        return "N/A"
