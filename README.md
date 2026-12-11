# MCP Server: B3 Finance

Servidor MCP (Model Context Protocol) que entrega dados da B3 e do Banco Central para qualquer cliente compatível com MCP, como o Claude Desktop, o Cursor ou um agente seu: cotação, múltiplos, histórico de preços, lucro trimestral, Piotroski, métricas de risco, SELIC, CDI, IPCA, PTAX, sinais de anomalia e notícias. É a versão em servidor das tools do [pipeline de inteligência financeira](../pipeline-inteligencia-financeira-b3), para outros agentes usarem as mesmas ferramentas sem passar pelo grafo.

O servidor tem 12 tools e fala por HTTP (`streamable-http`), com o stdio como alternativa. Ele também é publicado no gateway LiteLLM (ver [Pelo LiteLLM](#pelo-litellm)). O que ainda falta está em [Próximos passos](#próximos-passos).

## O que ele faz

Cada tool devolve um dicionário (ou uma lista deles) validado por modelos Pydantic. Por área:

- Mercado: cotação, 52 semanas e volume pela Brapi, com o yfinance de reserva se a Brapi não responde ou não tem o ticker. Múltiplos (P/L, P/VP, ROE, DY, LPA, EV/EBITDA) e histórico de preços pelo yfinance.
- Perfil: nome, setor e subsetor da B3, sumário do negócio e os maiores do setor com a posição da empresa, pela Brapi. Só funciona com `BRAPI_TOKEN`, porque não há fonte de reserva para o setor.
- Reconciliação: se o preço dividido pelo LPA diverge mais de 10% do P/L, o serviço descarta o LPA, para não entregar dois números que se contradizem.
- Balanços: lucro líquido, lucro bruto e receita dos 8 trimestres mais recentes, e a nota Piotroski calculada sobre os demonstrativos anuais, ambos pelo yfinance.
- Risco: Sharpe, Sortino, drawdown máximo, VaR 95% diário, beta e alpha no último ano, contra o IBOV, com a Selic do Banco Central como taxa livre de risco.
- Macro e notícias: SELIC, CDI, IPCA de 12 meses e dólar PTAX direto da API SGS do Banco Central, sem chave, e a série diária do CDI para quem precisa do acumulado de um período. Notícias pela Tavily, com a NewsAPI de reserva. Para perguntas abertas, como o motivo de uma queda no lucro, a `search_web` pesquisa na Tavily e devolve uma resposta curta com as páginas.

A detecção de anomalia junta seis regras com limites fixos no código: variação do dia de 5% ou mais (média até 10%, alta a partir daí), P/L negativo (alta), ROE negativo (média), prejuízo no último trimestre (alta), queda de mais de 30% no lucro do trimestre contra o mesmo do ano anterior (média) e Piotroski de 0 a 3 com os nove critérios avaliados (média). O resultado traz a descrição, a severidade, os sinais que dispararam com o texto de cada um em `detalhes`, as métricas avaliadas e os avisos.

## Ferramentas

| Ferramenta | O que devolve | Fontes |
|---|---|---|
| `get_stock_quote` | Cotação atual, variação no dia, faixa de 52 semanas e volume. | Brapi, com yfinance de reserva |
| `get_company_profile` | Nome, setor e subsetor da B3, valor de mercado, sumário do negócio e os maiores do setor com a posição da empresa. Ticker inexistente vira erro com sugestão. Devolve `dados` e `avisos`. | Brapi |
| `get_fundamental_data` | P/L, P/VP, ROE, DY, LPA, EV/EBITDA, margem líquida e dívida líquida/EBITDA. | yfinance |
| `get_historical_prices` | Fechamento e volume diários, de uma ação ou do Ibovespa (`IBOV` ou `^BVSP`). Períodos: `5d`, `1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`. | yfinance |
| `get_quarterly_history` | Lucro líquido, lucro bruto e receita dos 8 trimestres mais recentes, do mais recente ao mais antigo, com a `moeda`. | yfinance |
| `get_piotroski_score` | Nota de 0 a 9 pelos nove critérios de lucro, caixa, dívida, liquidez, diluição e margem bruta, com os critérios avaliados. | yfinance |
| `get_economic_indicators` | SELIC, CDI, IPCA 12m e PTAX, todos ou só o que você pedir em `indicador`. Devolve `dados` e `avisos`. | Banco Central (SGS) |
| `get_cdi_history` | Taxa diária do CDI em % ao dia, em cada dia útil do período, da mais antiga para a mais recente. Mesmos períodos do histórico de preços, `1y` por padrão. Devolve `dados` e `avisos`. | Banco Central (SGS, série 12) |
| `get_risk_metrics` | Sharpe, Sortino, drawdown máximo, VaR 95% diário, beta e alpha no último ano. Devolve `dados` e `avisos`. | yfinance (IBOV, `^BVSP`) e Banco Central (Selic) |
| `detect_stock_anomalies` | Se há anomalia, a severidade (`baixa`, `media` ou `alta`), os `sinais` que dispararam com o texto de cada um em `detalhes`, as `metricas_avaliadas` e os `avisos`. | Cálculo local, com yfinance |
| `search_financial_news` | Título, resumo, URL, fonte e data das notícias sobre um ticker ou tema. Devolve `dados` e `avisos`. | Tavily, NewsAPI de reserva |
| `search_web` | Pesquisa aberta na web para perguntas como "por que o lucro caiu no 3T26?": uma resposta curta (`resposta`, ou `null`) e as páginas com título, trecho, domínio e link (`resultados`). Devolve `dados` e `avisos`. | Tavily |

Os tickers aceitam o código com ou sem `.SA` (`VALE3`, `TAEE11.SA`). O histórico de preços aceita também o Ibovespa, como `IBOV` ou `^BVSP`, e as outras tools não.

O fechamento do histórico vem do yfinance já ajustado por proventos e desdobramentos, então o retorno calculado sobre ele inclui os dividendos.

A dívida líquida/EBITDA é uma aproximação: a dívida total menos o caixa, dividida pelo EBITDA, com os três valores vindos do `info` do yfinance. Vem `null` quando falta algum dos campos, quando o EBITDA é zero ou negativo, e para empresas do setor Financial Services, como bancos e seguradoras, cuja dívida faz parte da operação.

## Formato das respostas: `dados` e `avisos`

As tools de macro, notícias, risco, perfil e busca na web devolvem um objeto com duas partes: `dados`, com o que respondeu, e `avisos`, com o que ficou de fora. Um aviso tem estes campos:

| Campo | O que traz |
|---|---|
| `fonte` | Quem falhou, como `Banco Central (SGS)`, `Tavily`, `NewsAPI` ou `yfinance` |
| `causa` | O motivo, da mesma lista da tabela de erros (`timeout`, `autenticacao` etc.) |
| `retryable` | Se vale tentar de novo |
| `detalhe` | O que faltou, quando dá para dizer. Em `get_economic_indicators`, no BCB, é o nome da série (`SELIC`, `IPCA_12M`). `null` quando não se aplica |

Quando aparecem os avisos:

- `get_economic_indicators`, sem `indicador`: uma série que falha vira aviso, e as outras saem em `dados`. Com `indicador`, a falha vira erro, porque não há outra série para completar a resposta.
- `search_financial_news`: uma fonte que falha vira aviso, se a outra responde. Se nenhuma responde, a tool dá erro.
- `get_risk_metrics`: se a Selic não vem, o aviso aponta a fonte (Banco Central) e a causa, e Sharpe, Sortino e alpha ficam `null`. Os outros campos saem normalmente.
- `detect_stock_anomalies`: traz o campo `avisos` no próprio resultado, com as fontes que falharam (cotação, múltiplos, lucro trimestral e demonstrativos). Cada regra que dependia de uma fonte que falhou fica de fora: a variação do dia depende da cotação, e P/L e ROE, dos múltiplos. A tool só dá erro, com o da cotação, quando nada pôde ser avaliado.
- `get_company_profile`: se a lista dos maiores do setor falha, o perfil sai com `pares` `null` e um aviso com a causa. Se a Brapi não tem lista para o setor, o aviso traz `causa` `sem_pares`. Sem `BRAPI_TOKEN`, não há perfil e a tool dá erro `sem_configuracao`, sem aviso.
- `search_web`: a busca tem uma fonte só, então a falha vira erro e `avisos` vem sempre vazio. Sem `TAVILY_API_KEY`, o erro é `sem_configuracao`.
- `get_cdi_history`: também tem uma fonte só. Falha do Banco Central, ou período sem nenhum dia, vira erro, e `avisos` vem sempre vazio.

## Como rodar

```bash
uv sync
cp .env.example .env    # e preencha as chaves que for usar
uv run mcp-server-b3    # HTTP em http://127.0.0.1:8000/mcp
```

Ou direto pelo Python: `uv run python -m mcp_server_b3.server`.

O `Makefile` tem atalhos para os comandos do dia a dia (`make help` lista todos):

```bash
make install        # uv sync
make run            # HTTP em http://127.0.0.1:8000/mcp
make run-stdio      # o mesmo servidor por stdio
make test           # pytest -q, tudo mockado
make lint           # ruff check em src e tests
make check          # lista as 12 tools registradas, sem subir servidor
make inspector      # inspetor oficial do MCP, precisa de Node
make docker-up      # docker compose up --build -d
make docker-down
```

Sem o `make` (no Windows, ele se instala com `winget install ezwinports.make`), rode os comandos de cada alvo direto, como estão no `Makefile`.

O endpoint do MCP é `/mcp`, e `/health` responde `{"status": "ok"}` para healthcheck. O servidor escuta por padrão em `127.0.0.1:8000`, e `MCP_SERVER_HOST` e `MCP_SERVER_PORT` mudam isso.

O servidor HTTP não tem autenticação. `MCP_SERVER_HOST=0.0.0.0` só faz sentido atrás de um proxy (o LiteLLM cumpre esse papel) ou de uma rede que você controla, porque quem alcançar a porta gasta a sua cota de Brapi, Tavily e NewsAPI.

Para ver o servidor funcionando com um cliente MCP de verdade, o notebook `notebooks/01_testando_o_mcp.ipynb` sobe o servidor, chama as nove tools da primeira versão (as que ainda não tinham perfil nem busca web) e mostra os erros e os avisos. Ele conversa por stdio e liga esse transporte sozinho. Usa um grupo de dependências próprio: `uv sync --group notebooks`.

### Conectando a um cliente MCP

Com o servidor no ar, um cliente que aceita servidor remoto, como o Cursor, só precisa da URL:

```json
{
  "mcpServers": {
    "b3-finance": { "url": "http://localhost:8000/mcp" }
  }
}
```

### Pelo LiteLLM

O servidor está registrado no AI Gateway do LiteLLM com o nome `b3_finance`, e os agentes pedem as tools ao gateway em vez de falar direto com este processo. Chave de acesso, orçamento e grupos de acesso ficam por conta do LiteLLM, o que ajuda a compensar o HTTP sem autenticação: só o gateway precisa alcançar a porta.

Para registrar, abra *MCP Servers* no painel, clique em *Add New MCP Server*, dê o nome `b3_finance`, escolha o transporte HTTP e informe a URL `http://<host>:8000/mcp`. Se o LiteLLM roda num container, `localhost` aponta para o próprio container, então use o endereço em que o servidor está acessível para ele.

![Aba MCP Tools do servidor b3_finance no LiteLLM, listando as 9 tools](docs/imagens/litellm-mcp-tools.png)

A captura acima é de quando o servidor tinha 9 tools. Hoje são 12, com `get_company_profile`, `search_web` e `get_cdi_history`, e a aba mostra as que o gateway tiver registrado depois de atualizar a lista. A descrição de cada uma é a docstring da função, então é ela que o modelo lê para decidir qual chamar.

### Por stdio

Alguns clientes só abrem servidor local por comando, como o Claude Desktop (no `claude_desktop_config.json`). Para eles, ligue o stdio com `MCP_TRANSPORT=stdio`, e o cliente inicia o processo sem porta aberta:

```json
{
  "mcpServers": {
    "b3-finance": {
      "command": "uv",
      "args": ["--directory", "/caminho/absoluto/para/mcp-server-b3-finance", "run", "mcp-server-b3"],
      "env": {
        "MCP_TRANSPORT": "stdio",
        "BRAPI_TOKEN": "seu_token_aqui"
      }
    }
  }
}
```

Por stdio o servidor nunca escreve nada em stdout além do protocolo, e os logs vão para o stderr. Outra saída para o Claude Desktop é manter o HTTP e usar uma ponte como o `mcp-remote` apontando para a URL.

### Pelo Docker

A imagem usa o mesmo desenho do pipeline: um estágio monta o `.venv` com o `uv` a partir do `uv.lock`, e o estágio final leva só o `.venv` e o `src/`, com um usuário sem privilégio. As chaves vêm do `.env` na hora de rodar e nunca entram na imagem. O `docker-compose.yml` publica a porta só no localhost:

```bash
docker compose up --build -d     # http://localhost:8000/mcp
docker compose logs -f           # logs JSON do servidor
docker compose down
```

O container tem `HEALTHCHECK` no `/health`. Sem o compose, `docker build -t mcp-server-b3 .` e `docker run --rm -p 127.0.0.1:8000:8000 --env-file .env mcp-server-b3` fazem o mesmo.

Para usar o container por stdio, force o transporte e abra o stdin (`-i`, e nunca `-t`, porque o terminal corromperia o protocolo):

```json
{
  "mcpServers": {
    "b3-finance": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "--env-file", "/caminho/absoluto/.env", "-e", "MCP_TRANSPORT=stdio", "mcp-server-b3"]
    }
  }
}
```

## Variáveis de ambiente

| Variável | Onde conseguir | Precisa? |
|---|---|---|
| `BRAPI_TOKEN` (ou `BRAPI_API_KEY`) | [brapi.dev](https://brapi.dev), token no [painel](https://brapi.dev/dashboard), plano gratuito | Recomendada. Sem ela, a cotação vem do yfinance, mas `get_company_profile` dá erro, porque o perfil só vem da Brapi |
| `TAVILY_API_KEY` | [app.tavily.com](https://app.tavily.com), em "API Keys" | Para `search_web`, sem reserva, e para notícias, com a NewsAPI como reserva. Sem ela, `search_web` dá erro e as notícias passam à NewsAPI |
| `NEWS_API_KEY` | [newsapi.org/register](https://newsapi.org/register), plano gratuito | Para notícias, como reserva da Tavily |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING` ou `ERROR`. Os logs saem em JSON no stderr | Não. O padrão é `INFO` |
| `MCP_TRANSPORT` | `streamable-http` ou `stdio` | Não. O padrão é `streamable-http` |
| `MCP_SERVER_HOST` e `MCP_SERVER_PORT` | Onde o HTTP escuta. Só valem com `streamable-http` | Não. Os padrões são `127.0.0.1` e `8000` |

Se as duas variáveis da Brapi existirem, vale `BRAPI_TOKEN`.

O Banco Central e o yfinance não pedem chave. Sem nenhuma chave, ficam de fora o perfil da empresa, a busca na web e as notícias. Cotação, múltiplos, balanços, risco e anomalias seguem pelo yfinance.

## Erros e logs

Quando uma tool falha, o cliente recebe `is_error` com uma frase em português. Essa frase diz se vale tentar de novo: "Vale tentar de novo." ou "Tentar de novo não adianta.". Falha de fonte traz a frase. Parâmetro inválido, ticker inexistente e dados insuficientes trazem só o motivo, sem a frase, e não geram linha de log.

Cada falha de fonte gera uma linha JSON no stderr. O stdout fica reservado ao protocolo MCP, por isso o log não vai para lá. Este é um exemplo real, de um token inválido na Brapi ao consultar o WEGE3, com o horário omitido:

```json
{"ts": "...", "nivel": "ERROR", "evento": "erro", "tipo_erro": "fonte_indisponivel", "retryable": false, "causa": "autenticacao", "fonte": "Brapi", "operacao": "buscar_cotacao", "tipo_original": "AuthenticationError", "ticker": "WEGE3"}
```

O nível é `WARNING` quando `retryable` é `true` e `ERROR` quando é `false`. O servidor não repete chamadas sozinho. No log, o campo `retryable` serve a quem opera o servidor. Ao cliente, ele chega só dentro de `avisos`, nas tools que devolvem avisos: nas falhas que viram erro, o cliente recebe a frase, e não o campo.

O `tipo_original` traz o nome da classe de exceção que a biblioteca levantou (`AuthenticationError`, no exemplo). A mensagem da exceção não entra no log, porque pode trazer uma URL ou uma chave.

| `causa` | `retryable` | Quando acontece |
|---|---|---|
| `autenticacao` | `false` | HTTP 401 ou 403, token ou chave recusados. Também a chave inválida da Tavily (`InvalidAPIKeyError`) e da NewsAPI (`apiKeyInvalid`) |
| `limite_de_taxa` | `true` | HTTP 429, o `rateLimited` da NewsAPI, ou exceção com "ratelimit" no nome |
| `http_5xx` | `true` | HTTP 500 ou acima |
| `requisicao_invalida` | `false` | Outros erros 4xx. Na cotação, nos indicadores, nos trimestres, nos demonstrativos e no histórico, o 404 vira ausência de dado |
| `timeout` | `true` | Exceção com "timeout" no nome |
| `conexao` | `true` | Exceção com "connection", "connect", "dns" ou "gaierror" no nome, incluindo erro de DNS |
| `resposta_invalida` | `false` | `ValueError`, `KeyError` ou `TypeError`: a fonte pode ter mudado o formato |
| `resposta_vazia` | `true` | O benchmark `^BVSP` veio sem fechamento. Só em `get_risk_metrics`: é falha da fonte, não ausência de dado |
| `desconhecido` | `false` | Qualquer outra exceção |
| `sem_configuracao` | `false` | Chave ausente: nenhuma das de notícias (Tavily e NewsAPI), `TAVILY_API_KEY` em `search_web` ou `BRAPI_TOKEN` em `get_company_profile` |

## Testes

```bash
uv run pytest -q
```

A suíte cobre clients, services, tools, logs, cálculos, anomalias, Piotroski, risco, o servidor e a estrutura do notebook. A rede externa fica bloqueada pelo `pytest-socket`, com `--allow-hosts=127.0.0.1,::1` no `pyproject.toml`, e nenhum teste chama API real. O `tests/conftest.py` impede que o `.env` real entre nos testes. Não use `--disable-socket`: ele quebra o event loop do asyncio no Windows.

## Limitações conhecidas

- As anomalias usam limites fixos no código, sem ajuste por setor. Cada regra só acusa quando o dado de que ela precisa existe.
- Os múltiplos vêm só do yfinance, que às vezes se contradiz e demora a publicar os trimestres. O corte do LPA reduz o problema, mas não o resolve.
- Os trimestres vêm do yfinance, que pode deixar um trimestre de fora ou demorar a publicar o mais recente. Um trimestre pode vir sem lucro e sem receita. A comparação com o mesmo trimestre do ano anterior só é feita quando o trimestre de referência existe e tem lucro positivo.
- A moeda de `get_quarterly_history` vem de uma leitura da API privada do yfinance (`_data.cache_get`). Se o yfinance mudar isso, a moeda vira `null` e o log registra `moeda_nao_confirmada`, que traz o `ticker` e o `tipo_original`, sem `causa` nem `retryable`.
- O VaR é histórico (percentil 5 dos retornos do último ano), então só enxerga o que já aconteceu naquele intervalo.
- O Piotroski fica parcial para bancos, porque o yfinance não traz para eles o ativo e o passivo circulantes nem o custo da receita.
- O servidor não valida a data do relatório de cada demonstrativo. Cada um usa a coluna mais recente dele.
- Sem cache e sem limite de chamadas. Cada tool bate na API toda vez.

## Próximos passos

- Autenticação no transporte HTTP (hoje ele só deve ficar no localhost ou atrás de um proxy, como o LiteLLM) e o pipeline original consumindo este servidor (o `pipeline-b3-mcp` e a carteira já consomem pelo gateway)

## Estrutura

O desenho mostra o caminho de uma chamada: o cliente MCP (Claude Desktop, Cursor, LiteLLM ou um agente) manda um `tools/call` ao servidor, a tool chama o service do domínio (mercado, macro ou notícias), o service pede o dado aos clients das fontes externas, e a falha de todas as fontes volta ao cliente como erro.

![Arquitetura do MCP Server Financeiro: cliente MCP, servidor, tools por domínio, services, clients e fontes externas](docs/imagens/arquitetura-mcp.png)

O código em `src/mcp_server_b3` tem camadas numeradas, e cada uma só importa das de baixo:

```
src/mcp_server_b3/
├── core/       # Level 0: modelos Pydantic, exceções, logs JSON, cálculos, anomalias, Piotroski, risco e formatação PT-BR
├── clients/    # Level 1: Brapi, yfinance, Banco Central e notícias (Tavily e NewsAPI), com a classificação de erros
├── services/   # Level 2: mercado (fallback, reconciliação do LPA, anomalias, trimestral, Piotroski), macro, notícias e risco
├── tools/      # Level 3: as tools MCP, com docstring e tipagem
└── server.py   # Level 4: instância do FastMCP e ponto de entrada
notebooks/      # roteiro com um cliente MCP de verdade, por stdio
docs/           # decisoes.md: o porquê das escolhas de erro, log, dados e análise; imagens/ com a captura do LiteLLM
tests/          # clients, core, services, tools, servidor e notebook
```

## Stack

| Camada | Tecnologia |
|---|---|
| Protocolo | MCP, com FastMCP (`mcp`, travado em `>=1.2.0,<2`: a versão `2.3.0` tirou o `mcp.server.fastmcp`) |
| Modelos | Pydantic |
| Dados | Brapi, yfinance (`>=1.3`) e API SGS do Banco Central |
| Notícias | Tavily, NewsAPI de reserva |
| Testes | pytest, pytest-asyncio e pytest-socket |
| Ambiente | uv, Python 3.12+ |
