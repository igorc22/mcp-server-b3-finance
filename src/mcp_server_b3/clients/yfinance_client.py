import datetime
import json
import logging
import warnings
from typing import Any

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFTickerMissingError

from mcp_server_b3.clients.erros import e_nao_encontrado, falha_de_fonte
from mcp_server_b3.core.calculos import divida_liquida_sobre_ebitda
from mcp_server_b3.core.logs import registrar_evento
from mcp_server_b3.core.models import (
    Cotacao,
    DemonstrativosAnuais,
    HistoricoTrimestral,
    IndicadoresFundamentalistas,
    TrimestreLucro,
)


def _campo(linha, chave: str, conversor):
    """Valor da linha convertido; None se a coluna faltar ou o valor for NaN."""
    valor = linha.get(chave)
    if valor is None or pd.isna(valor):
        return None
    return conversor(valor)


SERIE_DA_MOEDA = "quarterlyNetIncome"
TRIMESTRES_NO_HISTORICO = 8
URL_SERIE = "https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{simbolo}"


def _moeda_da_serie(dados) -> str | None:
    """currencyCode do valor de maior asOfDate entre as séries de lucro trimestral; None se não houver."""
    try:
        valores = [
            valor
            for resultado in dados["timeseries"]["result"]
            for valor in (resultado.get(SERIE_DA_MOEDA) or [])
            if isinstance(valor, dict) and isinstance(valor.get("currencyCode"), str)
        ]
    except (KeyError, TypeError, AttributeError):
        return None
    if not valores:
        return None
    return max(valores, key=lambda valor: str(valor.get("asOfDate", "")))["currencyCode"]


def _moeda_dos_demonstrativos(ativo, simbolo: str) -> str | None:
    """Moeda dos demonstrativos, lida da série de lucro trimestral do Yahoo.

    O info["financialCurrency"] não serve: a VALE3 diz BRL e publica em dólar. A série vem pela
    API privada `ativo._data.cache_get` do yfinance (conferida na 1.3.0 e na 1.8). Essa é a única
    exceção engolida deste arquivo, por decisão: qualquer falha vira None e registra um evento de log.
    """
    inicio = int(datetime.datetime(2016, 12, 31).timestamp())
    amanha = datetime.date.today() + datetime.timedelta(days=1)
    fim = int(datetime.datetime.combine(amanha, datetime.time()).timestamp())
    url = (
        f"{URL_SERIE.format(simbolo=simbolo)}?symbol={simbolo}&type={SERIE_DA_MOEDA}"
        f"&period1={inicio}&period2={fim}"
    )
    try:
        moeda = _moeda_da_serie(json.loads(ativo._data.cache_get(url=url).text))
    except Exception as exc:  # noqa: BLE001 - API privada do yfinance: qualquer falha vira "moeda não confirmada"
        registrar_evento(logging.WARNING, "moeda_nao_confirmada", ticker=simbolo, tipo_original=type(exc).__name__)
        return None
    if moeda is None:
        registrar_evento(logging.WARNING, "moeda_nao_confirmada", ticker=simbolo, tipo_original="SerieSemMoeda")
    return moeda


def _anos_do_demonstrativo(demonstrativo: pd.DataFrame | None, chaves: tuple[str, ...]) -> tuple[dict, dict]:
    """Valores das chaves no ano mais recente e no anterior; sem segunda coluna, o anterior fica None."""
    atual = {chave: None for chave in chaves}
    anterior = {chave: None for chave in chaves}
    if demonstrativo is None or demonstrativo.empty:
        return atual, anterior

    colunas = sorted(demonstrativo.columns, reverse=True)
    for chave in chaves:
        if chave not in demonstrativo.index:
            continue
        linha = demonstrativo.loc[chave]
        atual[chave] = _campo(linha, colunas[0], float)
        if len(colunas) > 1:
            anterior[chave] = _campo(linha, colunas[1], float)
    return atual, anterior


class YFinanceClient:
    """Dados do Yahoo Finance. O sufixo .SA é colocado aqui."""

    @staticmethod
    def _format_ticker(ticker: str) -> str:
        t = ticker.strip().upper()
        if not t.endswith(".SA") and not t.startswith("^"):
            return f"{t}.SA"
        return t

    def buscar_cotacao(self, ticker: str) -> Cotacao | None:
        """Cotação pelo `info` do Yahoo; None se não houver preço."""
        simbolo = self._format_ticker(ticker)
        try:
            ativo = yf.Ticker(simbolo)
            info = ativo.info
            preco = info.get("currentPrice") or info.get("regularMarketPrice")
            if preco is None:
                return None

            variacao = None
            if "regularMarketChangePercent" in info and info["regularMarketChangePercent"] is not None:
                variacao = float(info["regularMarketChangePercent"])

            return Cotacao(
                ticker=ticker.upper().replace(".SA", ""),
                nome_empresa=info.get("longName") or info.get("shortName"),
                preco_atual=float(preco),
                variacao_dia_pct=variacao,
                minima_52s=info.get("fiftyTwoWeekLow"),
                maxima_52s=info.get("fiftyTwoWeekHigh"),
                volume_dia=info.get("regularMarketVolume"),
                fonte="YFinance",
            )
        except Exception as exc:
            if e_nao_encontrado(exc):
                return None
            raise falha_de_fonte("yfinance", "buscar_cotacao", exc, ticker=ticker) from exc

    def buscar_indicadores(self, ticker: str) -> IndicadoresFundamentalistas | None:
        """Múltiplos e margem do `info`. Só ROE e margem são multiplicados por 100 para virar %, pois o dividend yield já vem em %; a dívida líquida/EBITDA é aproximada a partir do `info`."""
        simbolo = self._format_ticker(ticker)
        try:
            ativo = yf.Ticker(simbolo)
            info = ativo.info
            pl = info.get("trailingPE") or info.get("forwardPE")
            pvp = info.get("priceToBook")
            dy = info.get("dividendYield") or None
            roe = (info.get("returnOnEquity") or 0.0) * 100 if info.get("returnOnEquity") else None
            lpa = info.get("trailingEps")
            ev_ebitda = info.get("enterpriseToEbitda")
            margem = round((info.get("profitMargins") or 0.0) * 100, 2) if info.get("profitMargins") else None

            # info sem preço e sem múltiplos é o ticker inexistente, não um ativo com campos vazios
            sem_preco = info.get("currentPrice") is None and info.get("regularMarketPrice") is None
            if sem_preco and all(v is None for v in (pl, pvp, dy, roe, lpa, ev_ebitda, margem)):
                return None

            return IndicadoresFundamentalistas(
                ticker=ticker.upper().replace(".SA", ""),
                preco_sobre_lucro=pl,
                preco_sobre_vp=pvp,
                dividend_yield_pct=dy,
                roe_pct=roe,
                lucro_por_acao=lpa,
                ev_ebitda=ev_ebitda,
                margem_liquida_pct=margem,
                divida_liquida_ebitda=divida_liquida_sobre_ebitda(
                    info.get("totalDebt"), info.get("totalCash"), info.get("ebitda"), info.get("sector")
                ),
                fonte="YFinance",
            )
        except Exception as exc:
            if e_nao_encontrado(exc):
                return None
            raise falha_de_fonte("yfinance", "buscar_indicadores", exc, ticker=ticker) from exc

    def buscar_trimestral(self, ticker: str) -> HistoricoTrimestral | None:
        """Lucro líquido, lucro bruto e receita dos 8 trimestres mais recentes, do mais recente ao mais antigo; None se não houver a linha de lucro."""
        simbolo = self._format_ticker(ticker)
        try:
            ativo = yf.Ticker(simbolo)
            financas = ativo.quarterly_financials
            if financas is None or financas.empty or "Net Income" not in financas.index:
                return None

            lucros = financas.loc["Net Income"]
            receitas = financas.loc["Total Revenue"] if "Total Revenue" in financas.index else pd.Series(dtype=float)
            brutos = financas.loc["Gross Profit"] if "Gross Profit" in financas.index else pd.Series(dtype=float)
            datas = sorted(financas.columns, reverse=True)[:TRIMESTRES_NO_HISTORICO]
            trimestres = [
                TrimestreLucro(
                    data_fim=pd.Timestamp(data).date(),
                    lucro_liquido=_campo(lucros, data, float),
                    lucro_bruto=_campo(brutos, data, float),
                    receita=_campo(receitas, data, float),
                )
                for data in datas
            ]
            return HistoricoTrimestral(
                ticker=ticker.upper().replace(".SA", ""),
                moeda=_moeda_dos_demonstrativos(ativo, simbolo),
                trimestres=trimestres,
                fonte="YFinance",
            )
        except Exception as exc:
            if e_nao_encontrado(exc):
                return None
            raise falha_de_fonte("yfinance", "buscar_trimestral", exc, ticker=ticker) from exc

    def buscar_demonstrativos(self, ticker: str) -> DemonstrativosAnuais | None:
        """Ano mais recente e o anterior dos demonstrativos anuais, para o Piotroski; None se os três vierem vazios."""
        simbolo = self._format_ticker(ticker)
        try:
            ativo = yf.Ticker(simbolo)
            financas, balanco, fluxo = ativo.financials, ativo.balance_sheet, ativo.cashflow
            if all(df is None or df.empty for df in (financas, balanco, fluxo)):
                return None

            atual: dict = {}
            anterior: dict = {}
            origens = (
                (financas, ("Net Income", "Total Revenue", "Cost Of Revenue")),
                (balanco, ("Total Assets", "Current Liabilities", "Current Assets", "Ordinary Shares Number")),
                (fluxo, ("Operating Cash Flow",)),
            )
            for demonstrativo, chaves in origens:
                do_atual, do_anterior = _anos_do_demonstrativo(demonstrativo, chaves)
                atual.update(do_atual)
                anterior.update(do_anterior)

            return DemonstrativosAnuais(
                ticker=ticker.upper().replace(".SA", ""),
                moeda=_moeda_dos_demonstrativos(ativo, simbolo),
                atual=atual,
                anterior=anterior,
                fonte="YFinance",
            )
        except Exception as exc:
            if e_nao_encontrado(exc):
                return None
            raise falha_de_fonte("yfinance", "buscar_demonstrativos", exc, ticker=ticker) from exc

    def buscar_historico(self, ticker: str, periodo: str = "1mo") -> list[dict[str, Any]]:
        """Abertura, máxima, mínima, fechamento e volume por dia; lista vazia se não houver dados."""
        simbolo = self._format_ticker(ticker)
        try:
            ativo = yf.Ticker(simbolo)
            # sem raise_errors o yfinance engole a falha de rede e devolve DataFrame vazio
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                hist = ativo.history(period=periodo, raise_errors=True)
            if hist.empty:
                return []
            resultado = []
            for data, linha in hist.iterrows():
                resultado.append({
                    "data": data.strftime("%Y-%m-%d"),
                    "abertura": _campo(linha, "Open", lambda v: round(float(v), 2)),
                    "maxima": _campo(linha, "High", lambda v: round(float(v), 2)),
                    "minima": _campo(linha, "Low", lambda v: round(float(v), 2)),
                    "fechamento": _campo(linha, "Close", lambda v: round(float(v), 2)),
                    "volume": _campo(linha, "Volume", int),
                })
            return resultado
        except Exception as exc:
            if e_nao_encontrado(exc) or isinstance(exc, YFTickerMissingError):
                return []
            raise falha_de_fonte("yfinance", "buscar_historico", exc, ticker=ticker) from exc
