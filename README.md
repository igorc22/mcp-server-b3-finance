# MCP Server: B3 Finance

Servidor MCP (Model Context Protocol) que entrega dados da B3 e do Banco Central para qualquer cliente compatível com MCP, como o Claude Desktop, o Cursor ou um agente seu: cotação, múltiplos, histórico de preços, SELIC, CDI, IPCA, PTAX, sinais de anomalia e notícias. É a versão em servidor das tools do [pipeline de inteligência financeira](../pipeline-inteligencia-financeira-b3), para outros agentes usarem as mesmas ferramentas sem passar pelo grafo.

Hoje o servidor roda só por stdio e tem 6 tools. Está no começo: o que ainda falta está em [Próximos passos](#próximos-passos).

## O que ele faz

Cada tool devolve um dicionário (ou uma lista deles) já validado por modelos Pydantic, e os dados vêm de quatro lugares:

- **Mercado:** cotação, 52 semanas e volume pela Brapi, com o yfinance de reserva se a Brapi não responde ou não tem o ticker. Múltiplos (P/L, P/VP, ROE, DY, LPA, EV/EBITDA) e histórico de preços pelo yfinance.
- **Reconciliação:** se o LPA devolvido não bate com o P/L (preço dividido pelo LPA diverge mais de 10% do P/L), o serviço descarta o LPA em vez de entregar dois números que se contradizem.
- **Macro:** SELIC, CDI, IPCA de 12 meses e dólar PTAX direto da API SGS do Banco Central, sem chave.
- **Notícias:** Tavily primeiro e NewsAPI de reserva. Sem nenhuma das duas chaves, a tool devolve lista vazia.

A detecção de anomalia hoje olha para três coisas: variação do dia de 5% ou mais (média até 10%, alta a partir daí), P/L negativo (alta) e ROE negativo (média). Ela devolve a descrição, a severidade e as métricas avaliadas.

## Ferramentas

| Ferramenta | O que devolve | Fontes |
|---|---|---|
| `get_stock_quote` | Cotação atual, variação no dia, faixa de 52 semanas e volume. | Brapi, com yfinance de reserva |
| `get_fundamental_data` | P/L, P/VP, ROE, DY, LPA, EV/EBITDA, margem líquida e dívida líquida/EBITDA. | yfinance |
| `get_historical_prices` | Fechamento e volume diários. Períodos: `5d`, `1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`. | yfinance |
| `get_economic_indicators` | SELIC, CDI, IPCA 12m e PTAX, todos ou só o que você pedir em `indicador`. | Banco Central (SGS) |
| `detect_stock_anomalies` | Se há anomalia, a descrição e a severidade (`baixa`, `media` ou `alta`). | Cálculo local |
| `search_financial_news` | Título, resumo, URL, fonte e data das notícias sobre um ticker ou tema. | Tavily, NewsAPI de reserva |

Os tickers aceitam o código com ou sem `.SA` (`VALE3`, `TAEE11.SA`).

## Como rodar

```bash
uv sync
cp .env.example .env    # e preencha as chaves que for usar
uv run mcp-server-b3    # sobe o servidor por stdio
```

Ou direto pelo Python:

```bash
uv run python -m mcp_server_b3.server
```

### Conectando a um cliente MCP

No Claude Desktop, Cursor ou outro cliente, adicione o servidor ao arquivo de configuração (no Claude Desktop, o `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "b3-finance": {
      "command": "uv",
      "args": ["--directory", "/caminho/absoluto/para/mcp-server-b3-finance", "run", "mcp-server-b3"],
      "env": {
        "BRAPI_TOKEN": "seu_token_aqui"
      }
    }
  }
}
```

## Chaves de API

| Variável | Onde conseguir | Precisa? |
|---|---|---|
| `BRAPI_TOKEN` | [brapi.dev](https://brapi.dev), token no [painel](https://brapi.dev/dashboard), plano gratuito | Recomendada. Sem ela, a cotação vem do yfinance |
| `TAVILY_API_KEY` | [app.tavily.com](https://app.tavily.com), em **API Keys** | Para notícias. Se faltar, tenta a NewsAPI |
| `NEWS_API_KEY` | [newsapi.org/register](https://newsapi.org/register), plano gratuito | Para notícias, como reserva da Tavily |

O Banco Central e o yfinance não pedem chave. Sem nenhuma chave, só as notícias ficam de fora.

## Testes

```bash
uv run pytest    # 3 testes, só da formatação
```

Por enquanto só o `core/formatting.py` tem teste. Clients, services e tools ainda não têm.

## Limitações conhecidas

- A detecção de anomalia é só um primeiro corte, com limites fixos no código. Ela não olha lucro trimestral nem Piotroski, que o pipeline usa.
- Os múltiplos vêm só do yfinance, que às vezes se contradiz e demora a publicar os trimestres. O corte do LPA reduz o problema, mas não o resolve.
- Os clients engolem qualquer erro e devolvem `None` ou lista vazia. Uma chave errada e uma API fora do ar se parecem com "não achei".
- Sem cache e sem limite de chamadas. Cada tool bate na API toda vez.

## Próximos passos

- Métricas de risco (Sharpe, Sortino, drawdown, VaR, beta, alpha) e Piotroski, como no pipeline
- Histórico trimestral de lucro, para a anomalia olhar a queda contra o mesmo trimestre do ano anterior
- Testes para clients, services e tools
- Cache para não buscar de novo um dado que acabou de chegar
- Dockerfile e transporte HTTP, para o servidor rodar fora da máquina do cliente

## Estrutura

O código em `src/mcp_server_b3` tem camadas numeradas, e cada uma só importa das de baixo:

```
src/mcp_server_b3/
├── core/       # Level 0: modelos Pydantic, exceções e formatação PT-BR
├── clients/    # Level 1: Brapi, yfinance, Banco Central e notícias (Tavily e NewsAPI)
├── services/   # Level 2: mercado (fallback e reconciliação do LPA, anomalias), macro e notícias
├── tools/      # Level 3: as tools MCP, com docstring e tipagem
└── server.py   # Level 4: instância do FastMCP e ponto de entrada
tests/          # formatação
```

## Stack

| Camada | Tecnologia |
|---|---|
| Protocolo | MCP, com FastMCP (`mcp`) |
| Modelos | Pydantic |
| Dados | Brapi, yfinance e API SGS do Banco Central |
| Notícias | Tavily, NewsAPI de reserva |
| Testes | pytest e pytest-asyncio |
| Ambiente | uv, Python 3.12+ |
