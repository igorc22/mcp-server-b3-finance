from typing import Dict, List, Optional
import requests
from mcp_server_b3.core.models import IndicadorMacro


class BCBClient:
    """Cliente para a API de Séries Temporais do Banco Central do Brasil (SGS/BCB)."""

    SERIES_PADRAO = {
        "SELIC": {"codigo": 432, "nome": "Taxa Selic Meta", "unidade": "% a.a."},
        "CDI": {"codigo": 4389, "nome": "Taxa CDI Acumulada", "unidade": "% a.a."},
        "IPCA_12M": {"codigo": 13522, "nome": "IPCA Acumulado 12 Meses", "unidade": "%"},
        "DOLAR_PTAX": {"codigo": 1, "nome": "Dólar Comercial (PTAX Venda)", "unidade": "R$"},
    }

    def __init__(self, timeout: int = 8):
        self.timeout = timeout
        self.base_url = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados/ultimos/1?formato=json"

    def consultar_indicador(self, chave: str) -> Optional[IndicadorMacro]:
        """Consulta o último valor de um indicador econômico do BCB."""
        chave_norm = chave.upper()
        meta = self.SERIES_PADRAO.get(chave_norm)
        if not meta:
            return None

        url = self.base_url.format(codigo=meta["codigo"])
        try:
            resp = requests.get(url, timeout=self.timeout)
            resp.raise_for_status()
            dados = resp.json()
            if not dados or not isinstance(dados, list):
                return None
            item = dados[0]
            return IndicadorMacro(
                nome=meta["nome"],
                codigo_bcb=meta["codigo"],
                valor=float(item["valor"].replace(",", ".")),
                unidade=meta["unidade"],
                data_referencia=item["data"],
            )
        except Exception:
            return None

    def consultar_todos(self) -> List[IndicadorMacro]:
        """Consulta os principais indicadores de uma vez."""
        resultados = []
        for chave in self.SERIES_PADRAO:
            ind = self.consultar_indicador(chave)
            if ind:
                resultados.append(ind)
        return resultados
