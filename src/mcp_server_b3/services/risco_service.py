from datetime import date

from mcp_server_b3.clients.bcb_client import BCBClient
from mcp_server_b3.clients.yfinance_client import YFinanceClient
from mcp_server_b3.core.exceptions import (
    FonteIndisponivelError,
    ParametroInvalidoError,
    TickerNaoEncontradoError,
)
from mcp_server_b3.core.formatting import sanitizar_ticker
from mcp_server_b3.core.logs import registrar_erro
from mcp_server_b3.core.models import Aviso, MetricasRisco
from mcp_server_b3.core.risco import alinhar_retornos, calcular_metricas

BENCHMARK = "^BVSP"
PERIODO_HISTORICO = "1y"


class RiscoService:
    """Métricas de risco de uma ação contra o IBOV, com a Selic como taxa livre de risco."""

    def __init__(self, yfinance_client: YFinanceClient | None = None, bcb_client: BCBClient | None = None):
        self.yfinance = yfinance_client or YFinanceClient()
        self.bcb = bcb_client or BCBClient()

    @staticmethod
    def _fechamentos(historico: list[dict]) -> dict[date, float]:
        """Fechamento por data; dia sem fechamento fica de fora."""
        return {
            date.fromisoformat(dia["data"]): dia["fechamento"]
            for dia in historico
            if dia["fechamento"] is not None
        }

    def obter_metricas(self, ticker: str) -> tuple[MetricasRisco, list[Aviso]]:
        """Métricas do último ano. Sem Selic, sai sem Sharpe, Sortino e alpha, com um aviso."""
        s_ticker = sanitizar_ticker(ticker)
        if not s_ticker:
            raise ParametroInvalidoError("ticker", "informe um código como PETR4")

        fechamentos_acao = self._fechamentos(self.yfinance.buscar_historico(s_ticker, periodo=PERIODO_HISTORICO))
        if not fechamentos_acao:
            raise TickerNaoEncontradoError(s_ticker)

        fechamentos_ibov = self._fechamentos(self.yfinance.buscar_historico(BENCHMARK, periodo=PERIODO_HISTORICO))
        if not fechamentos_ibov:
            # o benchmark deveria responder; vazio aqui é falha da fonte, não falta de dados da ação
            erro = FonteIndisponivelError(f"yfinance ({BENCHMARK})", causa="resposta_vazia", retryable=True)
            registrar_erro(erro, operacao="obter_metricas", ticker=s_ticker)
            raise erro

        avisos: list[Aviso] = []
        selic_aa = None
        try:
            selic_aa = self.bcb.consultar_indicador("SELIC").valor / 100
        except FonteIndisponivelError as exc:
            avisos.append(Aviso.de_erro(exc))

        metricas = calcular_metricas(fechamentos_acao, fechamentos_ibov, selic_aa)
        janela = len(alinhar_retornos(fechamentos_acao, fechamentos_ibov)[0])

        resultado = MetricasRisco(
            ticker=s_ticker,
            janela_pregoes=janela,
            benchmark=BENCHMARK,
            selic_aa_pct=None if selic_aa is None else round(selic_aa * 100, 2),
            fonte="YFinance e Banco Central (SGS)" if selic_aa is not None else "YFinance",
            **metricas,
        )
        return resultado, avisos
