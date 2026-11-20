from collections.abc import Callable

from mcp_server_b3.core.models import CriterioPiotroski, ResultadoPiotroski

Valores = dict[str, float | None]
Par = tuple[str, float | None]
TOTAL_CRITERIOS = 9


def _sem_dado(nome: str, pares: list[Par]) -> CriterioPiotroski | None:
    """Critério sem dado, se algum valor vier None; None quando todos existem."""
    faltantes = [rotulo for rotulo, valor in pares if valor is None]
    if not faltantes:
        return None
    return CriterioPiotroski(nome=nome, passou=None, detalhe=f"Sem dado: {', '.join(faltantes)}")


def _fora_da_condicao(nome: str, condicao: str) -> CriterioPiotroski:
    return CriterioPiotroski(nome=nome, passou=None, detalhe=f"Não avaliado: {condicao}")


def _resultado(nome: str, passou: bool, se_vale: str, se_nao_vale: str) -> CriterioPiotroski:
    return CriterioPiotroski(nome=nome, passou=passou, detalhe=se_vale if passou else se_nao_vale)


def _lucro_positivo(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Lucro líquido positivo (net_income)"
    lucro = atual.get("Net Income")
    return _sem_dado(nome, [("Net Income atual", lucro)]) or _resultado(
        nome, lucro > 0, "Net Income atual positivo", "Net Income atual não positivo")


def _fluxo_operacional_positivo(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Fluxo de caixa operacional positivo (ocf)"
    ocf = atual.get("Operating Cash Flow")
    return _sem_dado(nome, [("Operating Cash Flow atual", ocf)]) or _resultado(
        nome, ocf > 0, "Operating Cash Flow atual positivo", "Operating Cash Flow atual não positivo")


def _lucro_cresceu(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Lucro líquido crescente (ni_growth)"
    lucro, lucro_anterior = atual.get("Net Income"), anterior.get("Net Income")
    return _sem_dado(nome, [("Net Income atual", lucro), ("Net Income anterior", lucro_anterior)]) or _resultado(
        nome, lucro > lucro_anterior,
        "Net Income cresceu em relação ao ano anterior",
        "Net Income não cresceu em relação ao ano anterior")


def _caixa_acima_do_lucro(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Fluxo de caixa acima do lucro (cash_quality)"
    ocf, lucro = atual.get("Operating Cash Flow"), atual.get("Net Income")
    return _sem_dado(nome, [("Operating Cash Flow atual", ocf), ("Net Income atual", lucro)]) or _resultado(
        nome, ocf > lucro, "Operating Cash Flow acima do Net Income", "Operating Cash Flow não supera o Net Income")


def _ativos_cresceram(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Ativo total crescente (assets)"
    ativos, ativos_anterior = atual.get("Total Assets"), anterior.get("Total Assets")
    sem_dado = _sem_dado(nome, [("Total Assets atual", ativos), ("Total Assets anterior", ativos_anterior)])
    if sem_dado:
        return sem_dado
    if ativos <= 0 or ativos_anterior <= 0:
        return _fora_da_condicao(nome, "Total Assets precisa ser maior que zero nos dois anos")
    return _resultado(nome, ativos > ativos_anterior, "Total Assets cresceu", "Total Assets não cresceu")


def _passivo_circulante_caiu(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Passivo circulante em queda (debt)"
    passivo, passivo_anterior = atual.get("Current Liabilities"), anterior.get("Current Liabilities")
    sem_dado = _sem_dado(nome, [("Current Liabilities atual", passivo),
                                ("Current Liabilities anterior", passivo_anterior)])
    if sem_dado:
        return sem_dado
    if passivo <= 0 or passivo_anterior <= 0:
        return _fora_da_condicao(nome, "Current Liabilities precisa ser maior que zero nos dois anos")
    return _resultado(nome, passivo < passivo_anterior,
                      "Current Liabilities caiu", "Current Liabilities subiu ou ficou igual")


def _liquidez_melhorou(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Liquidez corrente crescente (liquidity)"
    ativo_circ, passivo_circ = atual.get("Current Assets"), atual.get("Current Liabilities")
    ativo_circ_ant, passivo_circ_ant = anterior.get("Current Assets"), anterior.get("Current Liabilities")
    sem_dado = _sem_dado(nome, [
        ("Current Assets atual", ativo_circ), ("Current Liabilities atual", passivo_circ),
        ("Current Assets anterior", ativo_circ_ant), ("Current Liabilities anterior", passivo_circ_ant),
    ])
    if sem_dado:
        return sem_dado
    if min(ativo_circ, passivo_circ, ativo_circ_ant, passivo_circ_ant) <= 0:
        return _fora_da_condicao(nome, "Current Assets e Current Liabilities precisam ser maiores que zero nos dois anos")
    return _resultado(nome, ativo_circ / passivo_circ > ativo_circ_ant / passivo_circ_ant,
                      "Current Ratio melhorou", "Current Ratio não melhorou")


def _sem_diluicao(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Sem diluição de ações (shares)"
    acoes, acoes_anterior = atual.get("Ordinary Shares Number"), anterior.get("Ordinary Shares Number")
    sem_dado = _sem_dado(nome, [("Ordinary Shares Number atual", acoes),
                                ("Ordinary Shares Number anterior", acoes_anterior)])
    if sem_dado:
        return sem_dado
    if acoes <= 0 or acoes_anterior <= 0:
        return _fora_da_condicao(nome, "Ordinary Shares Number precisa ser maior que zero nos dois anos")
    return _resultado(nome, acoes <= acoes_anterior,
                      "Número de ações não aumentou", "Número de ações aumentou (diluição)")


def _margem_bruta_melhorou(atual: Valores, anterior: Valores) -> CriterioPiotroski:
    nome = "Margem bruta crescente (margin)"
    receita, custo = atual.get("Total Revenue"), atual.get("Cost Of Revenue")
    receita_ant, custo_ant = anterior.get("Total Revenue"), anterior.get("Cost Of Revenue")
    sem_dado = _sem_dado(nome, [
        ("Total Revenue atual", receita), ("Cost Of Revenue atual", custo),
        ("Total Revenue anterior", receita_ant), ("Cost Of Revenue anterior", custo_ant),
    ])
    if sem_dado:
        return sem_dado
    if receita <= 0 or receita_ant <= 0:
        return _fora_da_condicao(nome, "Total Revenue precisa ser maior que zero nos dois anos")
    margem = (receita - custo) / receita
    margem_ant = (receita_ant - custo_ant) / receita_ant
    return _resultado(nome, margem > margem_ant, "Margem bruta melhorou", "Margem bruta não melhorou")


CRITERIOS: tuple[Callable[[Valores, Valores], CriterioPiotroski], ...] = (
    _lucro_positivo,
    _fluxo_operacional_positivo,
    _lucro_cresceu,
    _caixa_acima_do_lucro,
    _ativos_cresceram,
    _passivo_circulante_caiu,
    _liquidez_melhorou,
    _sem_diluicao,
    _margem_bruta_melhorou,
)


def _interpretar(pontuacao: int, avaliados: int) -> str:
    if avaliados < TOTAL_CRITERIOS:
        return f"Parcial: {avaliados} de {TOTAL_CRITERIOS} critérios avaliados"
    if pontuacao >= 7:
        return "Excelente (7 a 9)"
    if pontuacao >= 4:
        return "Bom (4 a 6)"
    return "Fraco (0 a 3)"


def calcular_piotroski(ticker: str, atual: Valores, anterior: Valores) -> ResultadoPiotroski:
    """Nota de 0 a 9 sobre o ano atual e o anterior. Dado ausente ou fora da condição deixa o critério sem avaliação, sem contar como zero."""
    criterios = [criterio(atual, anterior) for criterio in CRITERIOS]
    pontuacao = sum(c.passou is True for c in criterios)
    avaliados = sum(c.passou is not None for c in criterios)
    return ResultadoPiotroski(
        ticker=ticker,
        pontuacao=pontuacao,
        criterios_avaliados=avaliados,
        interpretacao=_interpretar(pontuacao, avaliados),
        criterios=criterios,
    )
