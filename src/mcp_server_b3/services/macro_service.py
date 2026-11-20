
from mcp_server_b3.clients.bcb_client import BCBClient
from mcp_server_b3.core.models import Aviso, IndicadorMacro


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
