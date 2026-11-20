import statistics
from datetime import date
from math import sqrt

from mcp_server_b3.core.exceptions import DadosInsuficientesError

PREGOES_NO_ANO = 252
MINIMO_PREGOES = 30
# abaixo disso a dispersão é ruído de ponto flutuante, não risco
_RUIDO = 1e-12


def _pct(valor: float | None) -> float | None:
    """Fração vira percentual com 2 casas; None continua None."""
    return None if valor is None else round(valor * 100, 2)


def _duas_casas(valor: float | None) -> float | None:
    return None if valor is None else round(valor, 2)


def alinhar_retornos(fechamentos_acao: dict[date, float], fechamentos_ibov: dict[date, float]) -> tuple[list[float], list[float]]:
    """Retornos diários da ação e do IBOV nas datas em comum; datas que só uma das séries tem ficam de fora."""
    datas = sorted(fechamentos_acao.keys() & fechamentos_ibov.keys())
    acao = [fechamentos_acao[d] for d in datas]
    ibov = [fechamentos_ibov[d] for d in datas]
    retornos_acao = [acao[i] / acao[i - 1] - 1 for i in range(1, len(acao))]
    retornos_ibov = [ibov[i] / ibov[i - 1] - 1 for i in range(1, len(ibov))]
    return retornos_acao, retornos_ibov


def calcular_metricas(
    fechamentos_acao: dict[date, float],
    fechamentos_ibov: dict[date, float],
    selic_aa: float | None,
) -> dict[str, float | None]:
    """Sharpe, Sortino, drawdown, VaR 95% diário, beta e alpha. Sem Selic, Sharpe, Sortino e alpha ficam None."""
    retornos_acao, retornos_ibov = alinhar_retornos(fechamentos_acao, fechamentos_ibov)
    if len(retornos_acao) < MINIMO_PREGOES:
        raise DadosInsuficientesError("pregões alinhados com o IBOV", MINIMO_PREGOES, len(retornos_acao))

    media = statistics.mean(retornos_acao)
    desvio = statistics.stdev(retornos_acao)
    rf_diaria = (1 + selic_aa) ** (1 / PREGOES_NO_ANO) - 1 if selic_aa is not None else None

    sharpe = None
    if rf_diaria is not None and desvio > _RUIDO:
        sharpe = (media - rf_diaria) / desvio * sqrt(PREGOES_NO_ANO)

    sortino = None
    negativos = [r for r in retornos_acao if r < 0]
    desvio_negativos = statistics.stdev(negativos) if len(negativos) >= 2 else 0.0
    if rf_diaria is not None and desvio_negativos > _RUIDO:
        sortino = (media - rf_diaria) / desvio_negativos * sqrt(PREGOES_NO_ANO)

    # drawdown sobre todos os fechamentos da ação, não só os alinhados com o IBOV
    fechamentos_ordenados = [fechamentos_acao[d] for d in sorted(fechamentos_acao)]
    pico = fechamentos_ordenados[0]
    max_drawdown = 0.0
    for preco in fechamentos_ordenados:
        pico = max(pico, preco)
        max_drawdown = min(max_drawdown, (preco - pico) / pico)

    var_95 = statistics.quantiles(retornos_acao, n=20, method="inclusive")[0]

    beta = None
    variancia_ibov = statistics.variance(retornos_ibov)
    if variancia_ibov > _RUIDO ** 2:
        beta = statistics.covariance(retornos_acao, retornos_ibov) / variancia_ibov

    alpha = None
    if selic_aa is not None and beta is not None:
        retorno_anual = (1 + media) ** PREGOES_NO_ANO - 1
        retorno_anual_ibov = (1 + statistics.mean(retornos_ibov)) ** PREGOES_NO_ANO - 1
        alpha = retorno_anual - (selic_aa + beta * (retorno_anual_ibov - selic_aa))

    return {
        "sharpe": _duas_casas(sharpe),
        "sortino": _duas_casas(sortino),
        "max_drawdown_pct": _pct(max_drawdown),
        "var_95_diario_pct": _pct(var_95),
        "beta": _duas_casas(beta),
        "alpha_anual_pct": _pct(alpha),
    }
