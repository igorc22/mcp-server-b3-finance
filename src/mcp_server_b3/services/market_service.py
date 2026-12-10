from typing import Any

from mcp_server_b3.clients.brapi_client import BrapiClient
from mcp_server_b3.clients.erros import agregar_falhas
from mcp_server_b3.clients.yfinance_client import YFinanceClient
from mcp_server_b3.core.anomalias import (
    piotroski_avaliavel,
    sinais_trimestrais,
    sinal_piotroski,
    trimestre_mais_recente,
)
from mcp_server_b3.core.exceptions import (
    FonteIndisponivelError,
    ParametroInvalidoError,
    TickerNaoEncontradoError,
)
from mcp_server_b3.core.formatting import sanitizar_ticker
from mcp_server_b3.core.models import (
    Aviso,
    Cotacao,
    HistoricoTrimestral,
    IndicadoresFundamentalistas,
    PerfilEmpresa,
    ResultadoAnomalia,
    ResultadoPiotroski,
    SinalDetalhe,
)
from mcp_server_b3.core.piotroski import calcular_piotroski

PERIODOS_VALIDOS = ("5d", "1mo", "3mo", "6mo", "1y", "2y", "5y")
# sanitizar_ticker tira o ^, então o índice precisa de atalho para chegar ao yfinance como ^BVSP
INDICE_IBOV = "^BVSP"
APELIDOS_DO_IBOV = ("IBOV", "^BVSP")
ORDEM_SEVERIDADE = {"baixa": 0, "media": 1, "alta": 2}
SEVERIDADE_POR_SINAL = {"prejuizo": "alta", "queda_lucro": "media", "piotroski_fraco": "media"}


class MarketService:
    """Dados de mercado da B3, com fonte de reserva e checagem de coerência."""

    TOLERANCIA_LPA = 0.10

    def __init__(self, brapi_client: BrapiClient | None = None, yfinance_client: YFinanceClient | None = None):
        self.brapi = brapi_client or BrapiClient()
        self.yfinance = yfinance_client or YFinanceClient()

    @staticmethod
    def _validar_ticker(ticker: str) -> str:
        """Ticker sanitizado; recusa o que fica vazio depois de limpo."""
        s_ticker = sanitizar_ticker(ticker)
        if not s_ticker:
            raise ParametroInvalidoError("ticker", "informe um código como PETR4")
        return s_ticker

    def obter_cotacao(self, ticker: str) -> Cotacao:
        """Cotação pela Brapi; se ela não responder, pelo yfinance."""
        s_ticker = self._validar_ticker(ticker)

        falhas: list[FonteIndisponivelError] = []
        fontes = (self.brapi.buscar_cotacao, self.yfinance.buscar_cotacao)
        for buscar in fontes:
            try:
                cotacao = buscar(s_ticker)
            except FonteIndisponivelError as exc:
                falhas.append(exc)
                continue
            if cotacao:
                return cotacao

        # sem cotação: falha de fonte vence a ausência do ticker, pois o ticker pode existir
        if falhas:
            raise agregar_falhas(falhas)
        raise TickerNaoEncontradoError(s_ticker)

    def obter_perfil(self, ticker: str) -> tuple[PerfilEmpresa, list[Aviso]]:
        """Perfil da Brapi com os maiores do setor. Pares que faltam viram aviso e o perfil segue com pares None."""
        s_ticker = self._validar_ticker(ticker)
        perfil = self.brapi.buscar_perfil(s_ticker)
        if perfil is None:
            raise TickerNaoEncontradoError(s_ticker)

        avisos: list[Aviso] = []
        try:
            pares = self.brapi.buscar_pares(s_ticker)
        except FonteIndisponivelError as exc:
            avisos.append(Aviso.de_erro(exc))
            pares = None
        else:
            if pares is None:
                avisos.append(Aviso(
                    fonte="Brapi",
                    causa="sem_pares",
                    retryable=False,
                    detalhe="setor sem lista de papéis",
                ))
        perfil.pares = pares
        return perfil, avisos

    def obter_indicadores(self, ticker: str) -> IndicadoresFundamentalistas:
        """Múltiplos do yfinance. Descarta o LPA se ele não bate com o P/L."""
        s_ticker = self._validar_ticker(ticker)
        indicadores = self.yfinance.buscar_indicadores(s_ticker)
        if not indicadores:
            raise TickerNaoEncontradoError(s_ticker)

        # preço/LPA deveria dar o P/L; sem cotação para checar, o LPA fica (a falha já foi logada)
        try:
            cotacao = self.yfinance.buscar_cotacao(s_ticker)
        except FonteIndisponivelError:
            cotacao = None
        if cotacao and indicadores.lucro_por_acao and indicadores.preco_sobre_lucro:
            preco = cotacao.preco_atual
            lpa = indicadores.lucro_por_acao
            pl = indicadores.preco_sobre_lucro
            if lpa > 0 and pl > 0:
                calc_pl = preco / lpa
                if abs(calc_pl - pl) / pl > self.TOLERANCIA_LPA:
                    indicadores.lucro_por_acao = None

        return indicadores

    def obter_historico(self, ticker: str, periodo: str = "1mo") -> list[dict[str, Any]]:
        """Fechamento e volume diários do período."""
        if ticker and ticker.strip().upper() in APELIDOS_DO_IBOV:
            s_ticker = INDICE_IBOV
        else:
            s_ticker = self._validar_ticker(ticker)
        if periodo not in PERIODOS_VALIDOS:
            raise ParametroInvalidoError("periodo", f"use um destes: {', '.join(PERIODOS_VALIDOS)}")
        historico = self.yfinance.buscar_historico(s_ticker, periodo=periodo)
        if not historico:
            raise TickerNaoEncontradoError(s_ticker)
        return historico

    def obter_historico_trimestral(self, ticker: str) -> HistoricoTrimestral:
        """Lucro líquido e receita dos trimestres publicados pelo yfinance."""
        s_ticker = self._validar_ticker(ticker)
        historico = self.yfinance.buscar_trimestral(s_ticker)
        if historico is None:
            raise TickerNaoEncontradoError(
                s_ticker,
                mensagem=f"Ticker '{s_ticker}' não encontrado ou sem trimestres publicados pelo yfinance.",
            )
        return historico

    def obter_piotroski(self, ticker: str) -> ResultadoPiotroski:
        """Piotroski F-Score com os dois últimos anos dos demonstrativos anuais do yfinance."""
        s_ticker = self._validar_ticker(ticker)
        demonstrativos = self.yfinance.buscar_demonstrativos(s_ticker)
        if demonstrativos is None:
            raise TickerNaoEncontradoError(
                s_ticker,
                mensagem=f"Ticker '{s_ticker}' não encontrado ou sem demonstrativos anuais publicados pelo yfinance.",
            )
        return calcular_piotroski(s_ticker, demonstrativos.atual, demonstrativos.anterior)

    @staticmethod
    def _buscar_opcional(buscar, avisos: list[Aviso], falhas: list[FonteIndisponivelError]):
        """Dado que só alimenta uma regra: falha de fonte vira aviso e a regra segue sem ele."""
        try:
            return buscar()
        except FonteIndisponivelError as exc:
            avisos.append(Aviso.de_erro(exc))
            falhas.append(exc)
            return None

    def detectar_anomalias(self, ticker: str) -> ResultadoAnomalia:
        """Regras sobre variação do dia, P/L, ROE, lucro trimestral e Piotroski. Fonte que falha vira aviso; sem nada para avaliar, levanta o erro da cotação."""
        s_ticker = self._validar_ticker(ticker)
        avisos: list[Aviso] = []
        falhas: list[FonteIndisponivelError] = []

        cotacao = self._buscar_opcional(lambda: self.obter_cotacao(s_ticker), avisos, falhas)
        indicadores = self._buscar_opcional(lambda: self.obter_indicadores(s_ticker), avisos, falhas)

        detalhes: list[SinalDetalhe] = []
        severidade = "baixa"
        metricas: list[str] = []

        if cotacao is not None:
            metricas.append("variacao_dia_pct")
            if cotacao.variacao_dia_pct is not None and abs(cotacao.variacao_dia_pct) >= 5.0:
                detalhes.append(SinalDetalhe(
                    tipo="variacao_dia",
                    descricao=f"Variação intradiária atípica de {cotacao.variacao_dia_pct:.2f}%",
                ))
                severidade = "media" if abs(cotacao.variacao_dia_pct) < 10.0 else "alta"

        if indicadores is not None:
            metricas.extend(["preco_sobre_lucro", "roe_pct"])

            if indicadores.preco_sobre_lucro is not None and indicadores.preco_sobre_lucro < 0:
                detalhes.append(SinalDetalhe(
                    tipo="pl_negativo",
                    descricao=f"P/L negativo ({indicadores.preco_sobre_lucro:.1f}), indicando prejuízo contábil",
                ))
                severidade = "alta"

            if indicadores.roe_pct is not None and indicadores.roe_pct < 0:
                detalhes.append(SinalDetalhe(tipo="roe_negativo", descricao=f"ROE negativo ({indicadores.roe_pct:.1f}%)"))
                if severidade == "baixa":
                    severidade = "media"

        trimestral = self._buscar_opcional(lambda: self.yfinance.buscar_trimestral(s_ticker), avisos, falhas)
        recente = trimestre_mais_recente(trimestral.trimestres) if trimestral is not None else None
        if recente is not None and recente.lucro_liquido is not None:
            metricas.append("lucro_trimestral")
            for tipo, descricao in sinais_trimestrais(trimestral.trimestres):
                detalhes.append(SinalDetalhe(tipo=tipo, descricao=descricao))
                severidade = max(severidade, SEVERIDADE_POR_SINAL[tipo], key=ORDEM_SEVERIDADE.__getitem__)

        demonstrativos = self._buscar_opcional(lambda: self.yfinance.buscar_demonstrativos(s_ticker), avisos, falhas)
        if demonstrativos is not None:
            piotroski = calcular_piotroski(s_ticker, demonstrativos.atual, demonstrativos.anterior)
            if piotroski_avaliavel(piotroski):
                metricas.append("piotroski")
            sinal = sinal_piotroski(piotroski)
            if sinal is not None:
                tipo, descricao = sinal
                detalhes.append(SinalDetalhe(tipo=tipo, descricao=descricao))
                severidade = max(severidade, SEVERIDADE_POR_SINAL[tipo], key=ORDEM_SEVERIDADE.__getitem__)

        # sem cotação e sem múltiplos, e sem lucro trimestral nem Piotroski avaliáveis, não há o que concluir;
        # a cotação é a primeira busca, então a primeira falha é a dela, e o erro de hoje segue valendo
        if not metricas:
            raise falhas[0]

        sinais = [d.tipo for d in detalhes]
        possui = len(detalhes) > 0
        desc = "; ".join(d.descricao for d in detalhes) if possui else "Nenhuma anomalia crítica identificada nos parâmetros avaliados."

        return ResultadoAnomalia(
            ticker=s_ticker,
            possui_anomalia=possui,
            descricao=desc,
            severidade=severidade,
            sinais=sinais,
            detalhes=detalhes,
            metricas_avaliadas=metricas,
            avisos=avisos,
        )
