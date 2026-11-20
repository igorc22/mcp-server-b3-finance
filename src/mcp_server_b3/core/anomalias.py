"""Sinais de anomalia do lucro trimestral e do Piotroski. Funções puras; só biblioteca padrão e os modelos de `core`.

O trimestre do ano anterior é casado pela data (365 dias antes, com janela), nunca pela posição na lista,
porque o yfinance pode não publicar um trimestre. Dado faltando nunca acusa: a regra é pulada.
"""
from datetime import date

from mcp_server_b3.core.models import ResultadoPiotroski, TrimestreLucro
from mcp_server_b3.core.piotroski import TOTAL_CRITERIOS

QUEDA_LUCRO_LIMITE = 0.30
PIOTROSKI_FRACO = 3
JANELA_ANO_ANTERIOR_DIAS = 20
_DIAS_NO_ANO = 365


def trimestre_mais_recente(trimestres: list[TrimestreLucro]) -> TrimestreLucro | None:
    """Trimestre com a data de fechamento mais recente; None se a lista estiver vazia."""
    return max(trimestres, key=lambda t: t.data_fim, default=None)


def _trimestre_do_ano_anterior(trimestres: list[TrimestreLucro], referencia: date) -> TrimestreLucro | None:
    """Trimestre cuja data está a 365 dias de `referencia`, mais ou menos a janela; o mais próximo vence."""
    candidatos = [
        (abs((referencia - t.data_fim).days - _DIAS_NO_ANO), t)
        for t in trimestres
        if abs((referencia - t.data_fim).days - _DIAS_NO_ANO) <= JANELA_ANO_ANTERIOR_DIAS
    ]
    return min(candidatos, key=lambda par: par[0])[1] if candidatos else None


def sinais_trimestrais(trimestres: list[TrimestreLucro]) -> list[tuple[str, str]]:
    """Prejuízo e queda de lucro no trimestre mais recente, em pares (tipo, descrição)."""
    recente = trimestre_mais_recente(trimestres)
    if recente is None or recente.lucro_liquido is None:
        return []

    lucro = recente.lucro_liquido
    data = f"{recente.data_fim:%d/%m/%Y}"
    sinais = []
    if lucro < 0:
        sinais.append(("prejuizo", f"O último trimestre, encerrado em {data}, fechou com prejuízo líquido."))

    anterior = _trimestre_do_ano_anterior(trimestres, recente.data_fim)
    if anterior is not None and anterior.lucro_liquido is not None and anterior.lucro_liquido > 0:
        variacao = (lucro - anterior.lucro_liquido) / anterior.lucro_liquido
        if variacao < -QUEDA_LUCRO_LIMITE:
            descricao = (
                f"O lucro líquido do trimestre encerrado em {data} caiu {abs(variacao):.0%} "
                "em relação ao mesmo trimestre do ano anterior."
            )
            sinais.append(("queda_lucro", descricao))
    return sinais


def piotroski_avaliavel(resultado: ResultadoPiotroski) -> bool:
    """True só com os nove critérios avaliados; nota parcial (banco, por exemplo) não serve para julgar."""
    return resultado.criterios_avaliados == TOTAL_CRITERIOS


def sinal_piotroski(resultado: ResultadoPiotroski) -> tuple[str, str] | None:
    """Sinal de Piotroski fraco, só quando o Piotroski é avaliável e a nota está na faixa fraca."""
    if not piotroski_avaliavel(resultado) or resultado.pontuacao > PIOTROSKI_FRACO:
        return None
    descricao = (
        f"Piotroski F-Score {resultado.pontuacao}/9 (faixa fraca, 0 a {PIOTROSKI_FRACO}): "
        "fundamentos frágeis no último ano."
    )
    return ("piotroski_fraco", descricao)
