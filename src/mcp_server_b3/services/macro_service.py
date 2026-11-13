from typing import List, Optional
from mcp_server_b3.clients.bcb_client import BCBClient
from mcp_server_b3.core.models import IndicadorMacro


class MacroService:
    """Serviço para consulta de dados macroeconômicos brasileiros."""

    def __init__(self, bcb_client: Optional[BCBClient] = None):
        self.bcb = bcb_client or BCBClient()

    def obter_taxas_principais(self) -> List[IndicadorMacro]:
        """Retorna taxas Selic, CDI, IPCA 12m e Dólar Ptax."""
        return self.bcb.consultar_todos()

    def obter_indicador(self, nome: str) -> Optional[IndicadorMacro]:
        """Obtém indicador específico (ex: SELIC, CDI, IPCA_12M, DOLAR_PTAX)."""
        return self.bcb.consultar_indicador(nome)
