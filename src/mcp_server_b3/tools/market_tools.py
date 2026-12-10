from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_server_b3.services.market_service import MarketService


def register_market_tools(mcp: FastMCP, service: MarketService) -> None:
    """Registra as tools de ação da B3."""

    @mcp.tool()
    def get_stock_quote(ticker: str) -> dict[str, Any]:
        """Cotação atual de uma ação da B3 (ex: PETR4, VALE3, ITUB4).

        Retorna preço atual em R$, variação percentual do dia, faixa de 52 semanas e volume.
        """
        cotacao = service.obter_cotacao(ticker)
        return cotacao.model_dump()

    @mcp.tool()
    def get_company_profile(ticker: str) -> dict[str, Any]:
        """Perfil de uma empresa da B3: nome, setor e subsetor da B3, valor de mercado, sumário do negócio e os maiores do setor por valor de mercado, com a posição da empresa.

        Ticker inexistente é erro, e a mensagem traz a sugestão de um papel parecido quando há (ex: WEGE4 sugere WEGE3). Sem o token da Brapi, é erro de fonte. Se a lista do setor não vier, `pares` vem null e `avisos` diz o motivo; o resto do perfil segue.
        A resposta traz `dados` (o perfil) e `avisos` (fontes que falharam, com o motivo em `causa`).
        """
        perfil, avisos = service.obter_perfil(ticker)
        return {
            "dados": perfil.model_dump(),
            "avisos": [a.model_dump() for a in avisos],
        }

    @mcp.tool()
    def get_fundamental_data(ticker: str) -> dict[str, Any]:
        """Múltiplos da empresa: P/L, P/VP, ROE, DY, LPA, EV/EBITDA e margem líquida. Campo sem dado vem null.

        divida_liquida_ebitda é uma aproximação: a dívida total menos o caixa, dividida pelo EBITDA. Vem null quando falta algum dos três dados ou quando o EBITDA não é positivo. Vem null também para empresas do setor Financial Services, como bancos e seguradoras, cuja dívida faz parte da operação.
        """
        indicadores = service.obter_indicadores(ticker)
        return indicadores.model_dump()

    @mcp.tool()
    def get_historical_prices(ticker: str, periodo: str = "1mo") -> list[dict[str, Any]]:
        """Histórico diário de preço (abertura, máxima, mínima, fechamento) e volume.

        Períodos aceitos: 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y. Para o índice Ibovespa, use IBOV (ou ^BVSP).
        """
        return service.obter_historico(ticker, periodo=periodo)

    @mcp.tool()
    def get_quarterly_history(ticker: str) -> dict[str, Any]:
        """Lucro líquido, lucro bruto e receita dos 8 trimestres publicados mais recentes, do mais recente ao mais antigo.

        A `moeda` vem da série de lucro do Yahoo e pode ser USD (PETR4 e VALE3 publicam em dólar). Ela vem null quando não deu para confirmar a moeda, e os valores seguem a moeda dela. Trimestres sem nenhum dado podem vir com lucro_liquido, lucro_bruto e receita null. O lucro_bruto vem null em todos quando o yfinance não traz a linha dele. O yfinance demora a publicar trimestres novos, então o mais recente pode faltar ou estar defasado.
        """
        historico = service.obter_historico_trimestral(ticker)
        return historico.model_dump()

    @mcp.tool()
    def get_piotroski_score(ticker: str) -> dict[str, Any]:
        """Piotroski F-Score: nota de 0 a 9 pelos 9 critérios de lucro, caixa, dívida, liquidez, diluição e margem bruta, comparando o último ano com o anterior.

        É a variante do pipeline. Critério sem dado vem com `passou` null e não conta como zero. A `interpretacao` só classifica a nota quando os 9 critérios foram avaliados; caso contrário vem "Parcial".
        """
        resultado = service.obter_piotroski(ticker)
        return resultado.model_dump()

    @mcp.tool()
    def detect_stock_anomalies(ticker: str) -> dict[str, Any]:
        """Avisa se a ação tem variação do dia de 5% ou mais, P/L negativo ou ROE negativo, prejuízo no último trimestre ou queda de mais de 30% no lucro do trimestre contra o mesmo do ano anterior, ou Piotroski de 0 a 3 com os 9 critérios avaliados.

        Devolve a severidade (baixa, media ou alta), `sinais` com o tipo de cada regra que disparou, `detalhes` com o tipo e o texto de cada uma (na mesma ordem de `sinais`), `metricas_avaliadas` com o que foi possível checar e `avisos` com as fontes que falharam (essas regras ficam de fora).
        """
        anomalia = service.detectar_anomalias(ticker)
        return anomalia.model_dump()
