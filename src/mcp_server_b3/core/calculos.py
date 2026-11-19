def divida_liquida_sobre_ebitda(divida_total: float | None, caixa: float | None,
                                ebitda: float | None, setor: str | None = None) -> float | None:
    """Dívida líquida sobre EBITDA, arredondada em 2 casas. Aproximação: não se aplica a bancos e seguradoras (setor "Financial Services"), cuja dívida faz parte da operação."""
    if setor == "Financial Services":
        return None
    if divida_total is None or caixa is None or ebitda is None or ebitda <= 0:
        return None
    return round((divida_total - caixa) / ebitda, 2)
