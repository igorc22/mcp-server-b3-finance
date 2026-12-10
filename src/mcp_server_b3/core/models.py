from datetime import UTC, date, datetime

from pydantic import BaseModel, Field

from mcp_server_b3.core.exceptions import FonteIndisponivelError


class Cotacao(BaseModel):
    """Cotação de uma ação num instante."""
    ticker: str = Field(description="Símbolo do ativo (ex: PETR4, VALE3)")
    nome_empresa: str | None = Field(default=None, description="Nome corporativo da empresa")
    preco_atual: float = Field(description="Preço atual em R$")
    variacao_dia_pct: float | None = Field(default=None, description="Variação percentual no dia")
    minima_52s: float | None = Field(default=None, description="Mínima das últimas 52 semanas")
    maxima_52s: float | None = Field(default=None, description="Máxima das últimas 52 semanas")
    volume_dia: float | None = Field(default=None, description="Volume financeiro negociado no dia")
    fonte: str = Field(description="Fonte dos dados (ex: Brapi, YFinance)")
    atualizado_em: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ParDoSetor(BaseModel):
    """Uma empresa da lista do setor, com o papel inteiro e o valor de mercado."""
    ticker: str = Field(description="Papel inteiro da empresa (ex: WEGE3)")
    nome: str = Field(description="Nome da empresa na lista da Brapi")
    valor_mercado: float | None = Field(default=None, description="Valor de mercado em R$")


class ParesDoSetor(BaseModel):
    """Os maiores do setor por valor de mercado e a posição da empresa consultada. Uma linha por empresa."""
    setor: str = Field(description="Nome do setor na lista da Brapi, em inglês (ex: Producer Manufacturing)")
    posicao: int | None = Field(default=None, description="Posição da empresa, 1 = maior valor de mercado; None se ela não está na lista")
    total: int = Field(description="Quantas empresas o setor tem na lista")
    pares: list[ParDoSetor] = Field(description="Os maiores do setor, do maior para o menor")


class PerfilEmpresa(BaseModel):
    """Cadastro e porte da empresa, com os maiores do setor. Campo que a Brapi não trouxe fica None."""
    ticker: str
    nome: str | None = Field(default=None, description="Nome da empresa (long_name da Brapi)")
    setor: str | None = Field(default=None, description="Setor da B3 em português (ex: Bens Industriais)")
    subsetor: str | None = Field(default=None, description="Subsetor da B3 em português (ex: Máquinas e Equipamentos)")
    valor_mercado: float | None = Field(default=None, description="Valor de mercado em R$")
    sumario: str | None = Field(default=None, description="Descrição do negócio")
    pares: ParesDoSetor | None = Field(default=None, description="Maiores do setor e posição da empresa; None se a lista não veio")
    fonte: str = Field(description="Fonte dos dados (ex: Brapi)")


class IndicadoresFundamentalistas(BaseModel):
    """Múltiplos e indicadores de rentabilidade. Campo que a fonte não trouxe fica None."""
    ticker: str
    preco_sobre_lucro: float | None = Field(default=None, description="P/L (Preço / Lucro)")
    preco_sobre_vp: float | None = Field(default=None, description="P/VP (Preço / Valor Patrimonial)")
    dividend_yield_pct: float | None = Field(default=None, description="Dividend Yield anual em %")
    roe_pct: float | None = Field(default=None, description="Return on Equity em %")
    lucro_por_acao: float | None = Field(default=None, description="LPA (Lucro por ação)")
    ev_ebitda: float | None = Field(default=None, description="Enterprise Value / EBITDA")
    margem_liquida_pct: float | None = Field(default=None, description="Margem Líquida em %")
    divida_liquida_ebitda: float | None = Field(default=None, description="Dívida Líquida / EBITDA")
    fonte: str = Field(description="Fonte primária dos múltiplos")


class TrimestreLucro(BaseModel):
    """Lucro líquido, lucro bruto e receita de um trimestre. Valor que a fonte não trouxe fica None."""
    data_fim: date = Field(description="Data de fechamento do trimestre")
    lucro_liquido: float | None = Field(default=None, description="Lucro líquido do trimestre, na moeda do histórico")
    lucro_bruto: float | None = Field(default=None, description="Lucro bruto do trimestre (receita menos custo dos produtos ou serviços), na moeda do histórico")
    receita: float | None = Field(default=None, description="Receita total do trimestre, na moeda do histórico")


class HistoricoTrimestral(BaseModel):
    """Resultados trimestrais de uma empresa, do mais recente ao mais antigo."""
    ticker: str
    moeda: str | None = Field(default=None, description="Moeda das demonstrações (ex: USD ou BRL); None quando não foi possível confirmar a moeda")
    trimestres: list[TrimestreLucro] = Field(description="Trimestres publicados, do mais recente ao mais antigo")
    fonte: str = Field(description="Fonte dos dados (ex: YFinance)")


class DemonstrativosAnuais(BaseModel):
    """Números anuais usados no Piotroski: o último ano e o anterior. Item que a fonte não trouxe fica None."""
    ticker: str
    moeda: str | None = Field(default=None, description="Moeda das demonstrações (ex: USD ou BRL); None quando não foi possível confirmar a moeda")
    atual: dict[str, float | None] = Field(description="Valores do ano mais recente, pelo nome do item no yfinance")
    anterior: dict[str, float | None] = Field(description="Valores do ano anterior, pelo nome do item no yfinance")
    fonte: str = Field(description="Fonte dos dados (ex: YFinance)")


class CriterioPiotroski(BaseModel):
    """Um dos nove critérios. passou None significa que faltou dado ou que o dado não permite avaliar."""
    nome: str = Field(description="Nome do critério com a chave interna do pipeline entre parênteses")
    passou: bool | None = Field(description="True se o critério vale, False se não vale, None sem dado")
    detalhe: str = Field(description="Explicação curta do resultado ou do dado que faltou")


class ResultadoPiotroski(BaseModel):
    """Nota Piotroski F-Score: critérios que valem somam pontos; só os avaliados entram na interpretação."""
    ticker: str
    pontuacao: int = Field(description="Quantos critérios valem (0 a 9)")
    criterios_avaliados: int = Field(description="Quantos critérios tiveram dado suficiente (0 a 9)")
    interpretacao: str = Field(description="Faixa da nota, ou quantos critérios foram avaliados se forem menos de 9")
    criterios: list[CriterioPiotroski]


class IndicadorMacro(BaseModel):
    """Valor mais recente de uma série do Banco Central."""
    nome: str = Field(description="Nome do indicador (ex: Selic, IPCA 12m, CDI)")
    codigo_bcb: int | None = Field(default=None, description="Código da série temporal no SGS/BCB")
    valor: float = Field(description="Valor numérico atual")
    unidade: str = Field(description="Unidade de medida (% a.a., %, R$, etc.)")
    data_referencia: str = Field(description="Data da última observação oficial")


class TaxaDiaria(BaseModel):
    """Taxa do CDI de um dia útil, como publicada pelo Banco Central."""
    data: str = Field(description="Dia útil, no formato AAAA-MM-DD")
    taxa_dia_pct: float = Field(description="Taxa do CDI no dia, em % ao dia")


class Aviso(BaseModel):
    """Fonte ou série que ficou de fora da resposta, com o motivo."""
    fonte: str = Field(description="Fonte que falhou (ex: Banco Central (SGS))")
    causa: str = Field(description="Causa da falha (ex: timeout, http_5xx)")
    retryable: bool = Field(description="Se vale tentar de novo")
    detalhe: str | None = Field(default=None, description="Detalhe da falha (ex: nome da série que faltou)")

    @classmethod
    def de_erro(cls, exc: FonteIndisponivelError) -> "Aviso":
        """Copia os campos do erro de fonte; detalhe vazio vira None."""
        return cls(fonte=exc.fonte, causa=exc.causa, retryable=exc.retryable, detalhe=exc.detalhe or None)


class NoticiaFinanceira(BaseModel):
    """Notícia de mercado com título, resumo, link e fonte."""
    titulo: str
    resumo: str | None = None
    url: str
    fonte: str
    publicado_em: str | None = None


class SinalDetalhe(BaseModel):
    """Uma regra de anomalia que disparou: o tipo (o mesmo de `sinais`) e o texto que a descreve."""
    tipo: str = Field(description="Tipo da regra, como variacao_dia, prejuizo ou queda_lucro")
    descricao: str = Field(description="Texto da regra, com os números que a fizeram disparar")


class ResultadoAnomalia(BaseModel):
    """Saída do detector de anomalias: se achou algo, o texto, a severidade e as fontes que ficaram de fora."""
    ticker: str
    possui_anomalia: bool
    descricao: str
    severidade: str = Field(description="baixa, media ou alta")
    sinais: list[str] = Field(default_factory=list, description="Tipos das regras que dispararam")
    detalhes: list[SinalDetalhe] = Field(default_factory=list, description="Uma entrada por sinal, na mesma ordem de sinais")
    metricas_avaliadas: list[str] = Field(default_factory=list)
    avisos: list[Aviso] = Field(default_factory=list, description="Fontes que falharam e não entraram na análise")


class MetricasRisco(BaseModel):
    """Métricas de risco e retorno de uma ação no último ano. Métrica sem dado, ou sem Selic, fica None."""
    ticker: str
    janela_pregoes: int = Field(description="Quantidade de retornos diários usados, com datas em comum com o benchmark")
    benchmark: str = Field(description="Índice de comparação (^BVSP, o IBOV)")
    selic_aa_pct: float | None = Field(default=None, description="Selic meta usada como taxa livre de risco, em % a.a.")
    sharpe: float | None = Field(default=None, description="Índice de Sharpe anualizado; None sem Selic")
    sortino: float | None = Field(default=None, description="Índice de Sortino anualizado; penaliza só as quedas; None sem Selic")
    max_drawdown_pct: float | None = Field(default=None, description="Maior queda do pico até o fundo, em %")
    var_95_diario_pct: float | None = Field(default=None, description="Perda diária que não é superada em 95% dos pregões (percentil 5 histórico), em %")
    beta: float | None = Field(default=None, description="Sensibilidade da ação ao benchmark")
    alpha_anual_pct: float | None = Field(default=None, description="Retorno anual acima do esperado pelo CAPM, em %; None sem Selic")
    fonte: str = Field(description="Fontes dos dados (ex: YFinance)")


class ResultadoWeb(BaseModel):
    """Uma página da busca na web: título, trecho cortado, domínio sem www e link."""
    titulo: str = Field(description="Título da página")
    trecho: str = Field(description="Trecho do conteúdo da página, cortado em 400 caracteres")
    dominio: str = Field(description="Domínio da página sem www (ex: valor.globo.com)")
    url: str = Field(description="Endereço completo da página")


class ResultadoBusca(BaseModel):
    """Resposta curta da busca, quando o provedor a devolve, e as páginas encontradas."""
    resposta: str | None = Field(default=None, description="Resposta curta do provedor; None quando ele não devolveu uma")
    resultados: list[ResultadoWeb] = Field(default_factory=list, description="Páginas encontradas, da mais relevante para a menos")
