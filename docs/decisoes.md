# Erros que o cliente consegue usar: as decisões por trás do servidor MCP da B3

Se cada client capturasse qualquer exceção e devolvesse `None` ou uma lista vazia, o modelo do outro lado veria a mesma resposta vazia para uma chave recusada, uma API fora do ar e um ticker inexistente. Este texto registra como separei esses casos, os motivos de cada escolha de arquitetura e o que ainda falta ajustar. Para ver o servidor funcionando com dados reais, o caminho direto é o notebook `notebooks/01_testando_o_mcp.ipynb`.

## Um lugar só para os dados financeiros

O pipeline de análise tem as próprias ferramentas de dados: cotação, indicadores do Banco Central, risco, Piotroski e detecção de anomalias. Elas funcionam, mas uma correção feita ali só vale para quem importa aquele módulo. Servir os mesmos dados por MCP dá a qualquer consumidor, seja o pipeline, um agente autônomo, o Claude Desktop ou o gateway LiteLLM, a mesma tool e a mesma estrutura de resposta.

Três defeitos apareceram só porque rodei o servidor com dados reais, e cada um teria ficado escondido em testes com dados fabricados. O yfinance devolvia a variação do dia e o dividend yield em percentual, mas o código multiplicava os dois por 100, e a PETR4 saía com mais de 100% de variação e disparava um alerta falso de anomalia. A VALE3 saía rotulada como BRL com valores em dólar. E um erro de DNS caía em "desconhecido", sem repetição. Corrigir isso num lugar só evita repetir a correção em cada projeto.

As regras de negócio futuras seguem o mesmo caminho: o corte de queda de lucro, a janela de risco ou a fonte de um indicador mudam aqui e valem para todos. Risco, Piotroski e lucro trimestral já rodam neste servidor, e o pipeline mantém cópias próprias até migrar. Elas divergem em quatro pontos de propósito. O VaR aqui é histórico em vez de Monte Carlo. Não existe taxa fixa de 10,75% quando a Selic falha. O Piotroski marca o critério sem dado como `null` em vez de zero. E o trimestre de comparação é casado pela data, não pela posição na lista. Quando o pipeline passar a consumir este servidor, esses quatro pontos vão alterar os valores que ele mostra.

## Não achar não é o mesmo que falhar

Uma consulta de cotação termina de um destes três jeitos, e cada um pede uma reação diferente:

- A fonte respondeu com o ativo, e eu devolvo a cotação.
- A fonte respondeu que não tem o ativo. A Brapi avisa com HTTP 404, e o yfinance devolve o `info` sem preço e sem dados, ou, no histórico, levanta `YFTickerMissingError` (ou uma subclasse dela). Aqui devolvo `None` na cotação e nos indicadores, e lista vazia no histórico, sem erro.
- A fonte não respondeu como deveria, por token recusado, timeout, limite de taxa ou resposta fora do formato. Aqui levanto `FonteIndisponivelError`, com a causa e a informação sobre tentar de novo.

O 404 foi o caso que mais pesou na escolha. Ele conta como "não existe" porque a fonte de fato respondeu, e tratá-lo como falha faria o modelo repetir uma consulta que nunca daria certo.

Quem junta as duas fontes é o `MarketService.obter_cotacao`. Ele pede à Brapi e, sem cotação, ao yfinance. Se alguma das duas falhou e nenhuma deu cotação, levanta a falha agregada, porque o ticker pode existir atrás da fonte que caiu, e ela fica repetível se qualquer uma das falhas for. `TickerNaoEncontradoError` só aparece quando todas as fontes responderam e nenhuma tinha o ativo. No histórico o yfinance é a única fonte, então a lista vazia já basta para levantar o mesmo erro. Os trimestres e o Piotroski seguem a mesma linha, só que o yfinance não separa um 404 de um ticker sem balanço publicado. Nesses dois casos a resposta é `TickerNaoEncontradoError` com uma mensagem que cobre os dois motivos.

## Classificar antes de decidir

`classificar_excecao` começa procurando um código HTTP, no próprio erro ou na resposta anexada a ele. 401 e 403 viram `autenticacao`, 429 vira `limite_de_taxa`, 5xx vira `http_5xx` e os outros 4xx viram `requisicao_invalida`. Sem código HTTP, olho o código de erro da NewsAPI (`apiKeyInvalid`, `rateLimited`) e só depois o nome da classe, porque o SDK da Brapi e o yfinance nem sempre expõem o status, e um `ReadTimeout` já carrega a palavra timeout. Por último vêm `ValueError`, `KeyError` e `TypeError`, que viram `resposta_invalida`. Esses três costumam indicar que a fonte mudou o formato e o código não lê mais o que ela manda.

O código HTTP vai na frente por ser o dado mais preciso, e o nome da classe serve de reserva. O que não cai em nenhuma regra vira `desconhecido`, sem repetição: repetir um erro de causa ignorada só gasta a cota.

## Retryable é informação

O servidor não repete nenhuma chamada sozinho. Uma repetição interna prenderia a resposta da tool por mais tempo e gastaria a cota gratuita das APIs sem que o modelo soubesse. Quem decide repetir é o cliente.

O campo `retryable` chega a quem precisa por dois caminhos. No log, quem opera o servidor o lê. Nas falhas que viram erro, o cliente MCP não recebe o campo, só `is_error` com uma frase em português, e a frase termina com "Vale tentar de novo." ou "Tentar de novo não adianta.". Como o modelo lê texto e não o campo, a decisão precisa estar escrita na mensagem. Nos avisos, o campo vai no JSON, dentro de `avisos`.

## Log em JSON, uma linha por evento

O stdout é o canal do protocolo MCP, e um `print` ali corrompe a sessão, então os logs vão para o stderr. Escolhi uma linha JSON por evento por dois motivos: quem opera o servidor lê com `grep`, e um script lê o mesmo arquivo como tabela. O notebook faz isso com `pandas` no fim da execução.

Esta é a linha que o servidor gera quando a Brapi recusa um token inválido ao consultar o WEGE3, sem o horário no início:

```json
{"ts": "...", "nivel": "ERROR", "evento": "erro", "tipo_erro": "fonte_indisponivel", "retryable": false, "causa": "autenticacao", "fonte": "Brapi", "operacao": "buscar_cotacao", "tipo_original": "AuthenticationError", "ticker": "WEGE3"}
```

Os campos fixos são `ts`, `nivel` e `evento`. Os de erro são `tipo_erro`, `causa`, `retryable`, `fonte`, `operacao` e `tipo_original`. O `tipo_original` guarda só o nome da classe da exceção que a biblioteca levantou, como `AuthenticationError` ou `ReadTimeout`. A mensagem fica de fora porque pode trazer uma URL ou uma chave. Ticker, query e indicador aparecem quando a operação os informa.

## ERROR pede uma pessoa, WARNING passa sozinho

O nível sai de um campo só, `retryable`. O que não passa sozinho vira `ERROR`, e o que passa vira `WARNING`. A regra vale para toda falha que chega a `registrar_erro`, e por ela `resposta_invalida` e `desconhecido` saem como `ERROR`, já que nenhuma das duas se resolve esperando.

Um caso concreto: com um token inválido na Brapi, a cotação do WEGE3 ainda chega pelo yfinance, e quem usa o modelo não percebe nada. A linha sai como `ERROR` mesmo assim, porque a resposta boa do yfinance não resolve o token e alguém precisa trocar a chave no `.env`.

Três situações não geram linha de log:

- parâmetro inválido, que é uma resposta normal ao cliente.
- ticker inexistente, pela mesma razão.
- dados insuficientes para o cálculo de risco (`DadosInsuficientesError`). Não é falha de fonte: a fonte respondeu, só não há pregões suficientes.

## Parcial vale mais que erro

O BCB tem quatro séries, e a falha de uma não deveria derrubar as outras. `consultar_todos` devolve as que responderam e um aviso para cada série que falhou, com o nome dela em `detalhe`. Só levanta erro quando as quatro falham, e aí a mensagem lista cada série e a causa. Com o IPCA de 12 meses fora do ar, a Selic continua na resposta e o modelo sabe qual série faltou.

As notícias seguem a mesma regra. Se a Tavily responde sem resultado e a NewsAPI falha, a resposta traz `dados` vazio e um aviso com a fonte e a causa. Sem o aviso, a falha ficaria só no log, e o modelo leria a lista vazia como "não há notícia", quando parte da busca nem aconteceu. Levantar erro em qualquer falha seria pior, porque o erro da NewsAPI secundária engoliria uma resposta válida da Tavily. Por isso a falha vai para `avisos`, e `dados` entrega o que a fonte principal retornou.

O perfil da empresa (`get_company_profile`) junta duas chamadas à Brapi: o cadastro do ticker e a lista dos maiores do setor. O cadastro é o que o usuário pediu, então sem ele a tool falha. A lista é complemento: se ela cai, o perfil sai com `pares` nulo e um aviso com a causa, porque descartar nome, setor e valor de mercado por causa dos pares jogaria fora uma resposta que estava certa. Quando a Brapi simplesmente não tem lista para o setor, o aviso traz a causa `sem_pares`, que não é falha de fonte e não gera linha de log.

As anomalias seguiram o mesmo caminho depois. No começo, falha de cotação ou de múltiplos derrubava a tool inteira, mesmo com lucro trimestral e Piotroski respondendo. Agora cada fonte que falha vira aviso no próprio resultado e só as regras que dependiam dela ficam de fora: a variação do dia depende da cotação, e P/L e ROE dependem dos múltiplos. O erro da cotação só aparece quando nenhuma regra pôde ser avaliada, porque aí "sem anomalia" seria uma conclusão sem base. Como `metricas_avaliadas` só lista o que foi checado, quem lê sabe o que ficou de fora.

A busca aberta (`search_web`) é o contrário. Tem uma fonte só, a Tavily, e sem reserva não há resposta parcial para completar: a falha vira erro e `avisos` vem sempre vazio. O campo existe só para o formato bater com as outras tools.

## Validação na borda, com mensagem que o modelo entende

Um `periodo` inválido não pode virar lista vazia, porque o modelo leria isso como "sem histórico para este ativo". `ParametroInvalidoError` diz o que chegou e o que é aceito, e o modelo corrige a chamada. As checagens são estas:

- `periodo` do histórico: só `5d`, `1mo`, `3mo`, `6mo`, `1y`, `2y` e `5y`, conferidos em `MarketService`.
- `limite` das notícias: de 1 a 20, conferido em `NewsService`.
- `limite` da busca na web: de 1 a 20, conferido em `WebService`. `consulta` vazia também é recusada.
- `ticker` vazio: recusado em todas as tools de ação, ou seja, cotação, indicadores, histórico, trimestral, Piotroski, anomalias, perfil e risco. `tema` vazio: recusado nas notícias.
- `indicador` do Banco Central: a lista de séries mora no `BCBClient`, então a conferência fica ali e não no serviço de macro.

## Uma conta aproximada, avisada

`divida_liquida_ebitda` é a dívida total menos o caixa, dividida pelo EBITDA. Os três valores vêm do `info` do yfinance, e não tenho como garantir que venham do mesmo trimestre. Com dívida de 600, caixa de 200 e EBITDA de 300, a conta dá 1,33, que pode diferir do número que a empresa divulga.

Devolvo `None` em dois casos: quando falta algum dos três campos e quando o EBITDA é zero ou negativo. Com EBITDA negativo a razão não quer dizer nada, e com zero a divisão nem existe. Zero também não serve de resposta, porque campo sem dado é `None` e um `0` faria o modelo ler dívida nula.

Para empresas do setor Financial Services, como bancos e seguradoras, a conta perde o sentido, porque a dívida faz parte da operação. O servidor olha o `sector` do `info` do yfinance e, quando ele é `Financial Services`, o campo vem `null` e a conta nem é feita. Nos demais setores vale a aproximação, avisada no README e na descrição da tool.

## Percentual que já vinha em percentual

O código de cotação multiplicava por 100 a variação do dia e o dividend yield, como se o yfinance entregasse fração. Com o yfinance `1.8.0`, os dois campos já vêm em percentual. Numa rodada do notebook, a PETR4 saiu com variação de 111,86% no dia, quando a diferença real entre o preço e o fechamento anterior era pouco mais de 1%, e a tool de anomalias disparou um alerta de severidade alta que não existia. O dividend yield saiu como 820,0 quando o certo era 8,2.

O ROE e a margem líquida chegam como fração, então esses dois continuam multiplicados. A regra é por campo, e descobri a unidade de cada um conferindo um valor real contra o preço, não lendo o código.

## Uma dependência travada de propósito

O `pyproject` pede `mcp` com `>=1.2.0,<2`. A versão `2.3.0` tirou o `mcp.server.fastmcp` e renomeou o `FastMCP` para `MCPServer`, e numa instalação nova o servidor nem importava. Tinha duas saídas: migrar a API agora, o que mexeria em `server.py` e nos quatro módulos de tools, ou travar a versão 1.x. Travei. A migração fica para uma mudança separada, feita com a suíte de testes e o notebook rodando, e o teto sai junto com ela.

## Rede bloqueada, mas não toda

Os testes não podem chamar API real, e para garantir isso uso o `pytest-socket` com `--allow-hosts=127.0.0.1,::1`, no `pyproject.toml`. A forma mais simples seria `--disable-socket`, mas ela quebra o event loop do asyncio no Windows. Esse loop cria um par de sockets locais para falar consigo mesmo, e o bloqueio total impede a criação. Com a lista de hosts, o localhost continua livre e o resto da internet fica de fora. O único caminho com rede de verdade é o notebook, executado à mão e fora da suíte.

## HTTP como padrão, stdio quando o cliente pede

O servidor fala os dois transportes que o MCP define, e a escolha vem de `MCP_TRANSPORT`. O padrão é `streamable-http`, porque o objetivo do projeto é ser um lugar só para os dados financeiros: o pipeline, um agente e o Claude Desktop falam com o mesmo processo, e um processo que fica no ar atende vários clientes sem cada um iniciar o seu. Escolhi esse transporte e não o SSE, porque o SSE foi marcado como legado na especificação do MCP.

O `stdio` continua disponível para clientes que só abrem servidor por comando, como o Claude Desktop, e eles ligam o transporte com `MCP_TRANSPORT=stdio` no `env` da configuração. O notebook faz o mesmo.

O HTTP não tem autenticação, e isso pesa mais do que parece. Quem alcança a porta gasta a cota gratuita de Brapi, Tavily e NewsAPI, então o padrão é escutar só em `127.0.0.1`. No Docker o processo precisa escutar em `0.0.0.0`, senão a porta publicada não o alcança, e quem restringe o acesso é o `docker-compose.yml`, que publica a porta só no localhost. O compose também fixa as três variáveis em `environment`. O `env_file` vence o `ENV` da imagem, e quem copiasse o `.env.example` com o host em `127.0.0.1` ficaria com um container no ar e uma porta que não responde.

A rota `/health` existe só para o `HEALTHCHECK` do Docker. Autenticação fica para quando o servidor sair do localhost.

## O LiteLLM na frente, sem o servidor saber dele

O servidor está registrado no AI Gateway do LiteLLM como `b3_finance`, e a captura da aba *MCP Tools* está em `docs/imagens/litellm-mcp-tools.png`. O plano inicial era subir o servidor sozinho e só pôr o gateway na frente quando aparecesse um segundo consumidor. Passei o registro para antes disso, porque ele resolve de uma vez o problema do HTTP sem autenticação: a chave de acesso, o orçamento e a lista de quem enxerga o servidor passam a ser do LiteLLM, e o processo continua escutando só onde o gateway chega.

O registro não mudou uma linha do servidor. O LiteLLM só precisa da URL `/mcp` e do transporte HTTP, e este repositório não importa nada dele. Se o gateway sair, os clientes que falam direto com o servidor continuam funcionando.

Duas consequências práticas. A docstring de cada tool aparece como descrição na aba do LiteLLM, então ela continua sendo o contrato com o modelo, só que agora com mais um lugar onde ficar desatualizada. E o nome da tool e dos campos do retorno agora é lido por quem passa pelo gateway: renomear quebra esses clientes sem aviso, e a mudança exige README, testes e o registro no LiteLLM juntos.

## Um contrato com dados e avisos

Se macro e notícias devolvessem só uma lista, a falha de uma fonte apareceria apenas no log, e quem consome a resposta não saberia que uma série do BCB ou uma fonte de notícias ficou de fora. Por isso a resposta tem duas partes: `dados`, com o que respondeu, e `avisos`, com o que ficou de fora. Fixei o formato enquanto o servidor ainda não tinha consumidor fora dos testes e do notebook, porque mudá-lo depois obrigaria a mexer em cada consumidor junto.

Cada aviso traz `fonte`, `causa`, `retryable` e `detalhe`. O `detalhe` diz o que faltou quando isso é possível. Em `get_economic_indicators`, no BCB, é o nome da série (`SELIC`, `IPCA_12M`). Nas notícias e no cálculo de risco ele fica vazio, e a causa diz o motivo. Lista de avisos vazia quer dizer que nada ficou de fora.

`get_economic_indicators`, `search_financial_news` e `get_risk_metrics` devolvem esse formato. Com um `indicador` específico, `get_economic_indicators` não tem outra série para completar a resposta, então a falha vira erro. `detect_stock_anomalies` traz o campo `avisos` no próprio resultado, com as fontes de lucro trimestral e de Piotroski que falharam. Falha na cotação ou nos múltiplos continua sendo erro, porque sem eles não há análise.

## O trimestre certo é o da data

Para comparar o lucro do último trimestre com o do ano anterior, não pego o item que ocupa a mesma posição na lista. Procuro o trimestre cuja data de fechamento está a 365 dias da data do último, com uma janela de 20 dias para mais ou para menos, e fico com o mais próximo. O yfinance às vezes deixa um trimestre de fora da série. Uma ação chegou a vir sem o trimestre de um ano antes, e pela posição na lista a conta teria comparado trimestres diferentes sem avisar.

Se o trimestre de referência não existe, se o lucro dele é zero ou negativo, ou se falta o lucro do último trimestre, a regra fica de fora. Uma queda de 30% contra um lucro negativo não diz nada, e o código não a acusa. A regra dispara quando o lucro atual fica mais de 30% abaixo do lucro do ano anterior.

## Piotroski igual ao do pipeline, com buracos marcados

O Piotroski tem os mesmos nove critérios e a mesma faixa de interpretação do pipeline, para que a nota de uma ação não dependa de qual lado fez a conta. A diferença aparece quando falta um número. O pipeline conta o critério sem dado como zero, o que faz a empresa parecer pior do que os dados mostram. Aqui o critério sem dado sai com `passou` null, e `criterios_avaliados` informa quantos foram avaliados.

Quando um valor de que o critério precisa é zero ou negativo, ele também fica sem avaliação, em vez de gerar um quociente sem sentido. Isso vale para os critérios que comparam ativo total, passivo circulante, ações em circulação e receita, e não só para os que dividem.

A faixa só vale com os nove critérios avaliados: "Excelente (7 a 9)", "Bom (4 a 6)" ou "Fraco (0 a 3)". Com menos, a interpretação vira "Parcial: N de 9 critérios avaliados". Bancos caem nesse caso, porque o yfinance não traz para eles o ativo e o passivo circulantes nem o custo da receita. Pela mesma razão, a regra de Piotroski fraco da anomalia só dispara com os nove avaliados, e um banco não é acusado por uma nota parcial.

## Risco sem reserva escondida

O risco é calculado sobre o último ano de pregões da ação, contra o IBOV (`^BVSP`), com a Selic meta do Banco Central como taxa livre de risco. O pipeline tem uma reserva de 10,75% para quando a API da Selic cai, e aqui não coloquei nenhuma. Sem a Selic, Sharpe, Sortino e alpha saem `null` e um aviso explica o motivo, enquanto drawdown, VaR e beta saem normalmente. Um número fixo no lugar do dado real daria uma resposta com cara de certa sem ser, e preferi o campo vazio.

O VaR é histórico: o percentil 5 dos retornos diários do último ano. O pipeline usa simulação de Monte Carlo. A versão histórica é determinística, então o mesmo histórico sempre dá o mesmo número, e o custo é que ela só enxerga o que já aconteceu. O drawdown usa todos os fechamentos da ação, inclusive os dias em que o IBOV não tem dado.

As guardas da conta:

- com menos de 30 retornos alinhados com o IBOV, a tool levanta `DadosInsuficientesError`. Ele não é repetível, porque repetir a consulta não traz pregões novos.
- Sharpe fica `null` quando o desvio dos retornos diários é até 1e-12, e Sortino fica `null` quando o desvio dos retornos negativos é até 1e-12. Abaixo disso a divisão daria só ruído de ponto flutuante. O Sortino também fica `null` com menos de dois retornos negativos.
- beta fica `null` quando o IBOV quase não varia no período.
- um `^BVSP` sem nenhum fechamento indica falha da fonte, e não um ticker sem dado. Vira `FonteIndisponivelError` com a causa `resposta_vazia`, repetível, e gera linha de log como qualquer falha de fonte.

## Moeda vinda da série, não do resumo

O campo `financialCurrency` do resumo do yfinance diz BRL para a VALE3, mas a série de lucro e os próprios valores estão em dólar. Por isso não uso o resumo. A moeda vem do `currencyCode` da série `quarterlyNetIncome` do Yahoo, lida pela API privada `_data.cache_get` do yfinance, e é por isso que o projeto pede `yfinance>=1.3`. O custo é real: uma mudança interna do yfinance pode quebrar a leitura, e essa API não tem contrato público.

Quando a moeda não é confirmada, o campo vem `null`, e nunca BRL por padrão. Um valor em dólar com etiqueta de real engana mais do que um campo vazio. A falha vai para o log como `moeda_nao_confirmada`, com o ticker e o tipo original da exceção. Esse evento não traz `causa` nem `retryable`, porque não é uma falha que impeça a resposta: só a moeda fica de fora. PETR4 e VALE3 publicam em dólar, e a resposta de cada uma traz a moeda que a série informa.

## DNS e chave inválida pedem condutas diferentes

Um erro de DNS e uma chave recusada chegam para quem consulta do mesmo jeito: a notícia ou a cotação não volta. A causa e a conduta são outras. Uma falha de DNS costuma passar sozinha quando a rede volta, então vira `conexao` e é repetível. Uma chave inválida não passa sozinha, então vira `autenticacao` e não é repetível, e ninguém fica repetindo uma chave recusada.

A Tavily recusa a chave com `InvalidAPIKeyError`, e a NewsAPI com o código `apiKeyInvalid` no corpo da resposta. As duas caem em `autenticacao`. O `rateLimited` da NewsAPI é limite de taxa, como o HTTP 429, e continua repetível.

## A data da Selic é a de hoje

A série 432 do Banco Central, a Selic meta, é diária e vem preenchida até a próxima reunião do Copom. Pedir só o último item devolvia o valor certo com data futura, e numa rodada a `data_referencia` apareceu semanas adiante do dia em que eu rodava o servidor. Por isso o `BCBClient` pede uma janela de 120 dias terminada em hoje e fica com a última observação. A janela cobre o IPCA de 12 meses, que é mensal, e as outras três séries.

A falta de chave de notícias (`sem_configuracao`) gera uma linha `ERROR` como qualquer outra falha de fonte. Alguém precisa preencher o `.env`, e sem a linha o log ficaria calado justamente quando a busca inteira está desligada.

## O IBOV e o CDI diário para quem calcula a carteira

O orquestrador de carteira precisa comparar uma carteira inteira com o IBOV e com o CDI no último ano, e o servidor não entregava nenhum dos dois. O `get_historical_prices` recusava o `^BVSP` porque o `sanitizar_ticker` tira o `^` e sobrava `BVSP`, que o yfinance não conhece. A série do CDI que o servidor já lia, a 4389, é a taxa anualizada do dia, e acumular um ano a partir dela exige converter cada dia. A série 12 já vem em % ao dia, uma observação por dia útil, e o acumulado é só o produto de (1 + taxa/100).

Mudar a regra do `sanitizar_ticker` mexeria nas outras dez tools de ação, então o atalho mora só no `obter_historico`: `IBOV` ou `^BVSP` viram `^BVSP` antes da limpeza. O CDI diário virou uma tool própria, `get_cdi_history`, em vez de um parâmetro novo em `get_economic_indicators`, porque uma devolve o último valor de quatro séries e a outra devolve uma série inteira. Ela segue o envelope `dados` e `avisos`, com `avisos` sempre vazio: a fonte é uma só, e a falha vira erro, como na `search_web`.

A série 12 vem com ponto decimal (`"0.050788"`), e as outras séries do SGS vêm com vírgula (`"13,45"`). O client aceita os dois.

## O que ainda não resolvi

- Os fechamentos do histórico vêm arredondados a 2 casas, e o cálculo de risco usa esses valores. A diferença deve ser pequena, mas não medi.
- O servidor não valida a data do relatório de cada demonstrativo. Cada um usa a coluna mais recente dele, e se balanço e DRE estiverem em anos diferentes, o Piotroski pode misturar os dois sem avisar.
