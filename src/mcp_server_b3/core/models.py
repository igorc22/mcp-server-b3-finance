from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class Cotacao(BaseModel):
    """Informações resumidas de cotação de um ativo."""
    ticker: str = Field(description="Símbolo do ativo (ex: PETR4, VALE3)")
    nome_empresa: Optional[str] = Field(default=None, description="Nome corporativo da empresa")
    preco_atual: float = Field(description="Preço atual em R$")
    variacao_dia_pct: Optional[float] = Field(default=None, description="Variação percentual no dia")
    minima_52s: Optional[float] = Field(default=None, description="Mínima das últimas 52 semanas")
    maxima_52s: Optional[float] = Field(default=None, description="Máxima das últimas 52 semanas")
    volume_dia: Optional[float] = Field(default=None, description="Volume financeiro negociado no dia")
    fonte: str = Field(description="Fonte dos dados (ex: Brapi, YFinance)")
    atualizado_em: datetime = Field(default_factory=datetime.utcnow)


class IndicadoresFundamentalistas(BaseModel):
    """Múltiplos e indicadores de valuation e rentabilidade."""
    ticker: str
    preco_sobre_lucro: Optional[float] = Field(default=None, description="P/L (Preço / Lucro)")
    preco_sobre_vp: Optional[float] = Field(default=None, description="P/VP (Preço / Valor Patrimonial)")
    dividend_yield_pct: Optional[float] = Field(default=None, description="Dividend Yield anual em %")
    roe_pct: Optional[float] = Field(default=None, description="Return on Equity em %")
    lucro_por_acao: Optional[float] = Field(default=None, description="LPA (Lucro por ação)")
    ev_ebitda: Optional[float] = Field(default=None, description="Enterprise Value / EBITDA")
    margem_liquida_pct: Optional[float] = Field(default=None, description="Margem Líquida em %")
    divida_liquida_ebitda: Optional[float] = Field(default=None, description="Dívida Líquida / EBITDA")
    fonte: str = Field(description="Fonte primária dos múltiplos")


class IndicadorMacro(BaseModel):
    """Indicador econômico brasileiro (Banco Central / IPEA)."""
    nome: str = Field(description="Nome do indicador (ex: Selic, IPCA 12m, CDI)")
    codigo_bcb: Optional[int] = Field(default=None, description="Código da série temporal no SGS/BCB")
    valor: float = Field(description="Valor numérico atual")
    unidade: str = Field(description="Unidade de medida (% a.a., %, R$, etc.)")
    data_referencia: str = Field(description="Data da última observação oficial")


class NoticiaFinanceira(BaseModel):
    """Notícia corporativa ou fato relevante de mercado."""
    titulo: str
    resumo: Optional[str] = None
    url: str
    fonte: str
    publicado_em: Optional[str] = None


class ResultadoAnomalia(BaseModel):
    """Resultado de detecção de anomalias estatísticas."""
    ticker: str
    possui_anomalia: bool
    descricao: str
    severidade: str = Field(description="baixa, media ou alta")
    metricas_avaliadas: List[str] = Field(default_factory=list)
