from datetime import date, timedelta

from mcp_server_b3.clients.bcb_client import BCBClient
from mcp_server_b3.core.exceptions import ParametroInvalidoError
from mcp_server_b3.core.models import Aviso, IndicadorMacro, TaxaDiaria

DIAS_POR_PERIODO = {"5d": 7, "1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "2y": 731, "5y": 1827}


class MacroService:
    """Taxas do Banco Central."""

    def __init__(self, bcb_client: BCBClient | None = None):
        self.bcb = bcb_client or BCBClient()

    def obter_taxas_principais(self) -> tuple[list[IndicadorMacro], list[Aviso]]:
        """SELIC, CDI, IPCA 12m e dólar PTAX. Devolve os indicadores que responderam e um aviso por série que falhou."""
        indicadores, falhas = self.bcb.consultar_todos()
        return indicadores, [Aviso.de_erro(falha) for falha in falhas]

    def obter_indicador(self, nome: str) -> IndicadorMacro:
        """Um indicador pelo nome (SELIC, CDI, IPCA_12M ou DOLAR_PTAX)."""
        return self.bcb.consultar_indicador(nome)

    def obter_cdi_diario(self, periodo: str = "1y", hoje: date | None = None) -> list[TaxaDiaria]:
        """Taxa diária do CDI nos últimos dias do período (5d, 1mo, 3mo, 6mo, 1y, 2y ou 5y)."""
        if periodo not in DIAS_POR_PERIODO:
            raise ParametroInvalidoError("periodo", f"use um destes: {', '.join(DIAS_POR_PERIODO)}")
        fim = hoje or date.today()
        inicio = fim - timedelta(days=DIAS_POR_PERIODO[periodo])
        return self.bcb.consultar_cdi_diario(inicio, fim)
