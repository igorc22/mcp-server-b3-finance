from datetime import date, timedelta
from typing import ClassVar

import requests

from mcp_server_b3.clients.erros import agregar_falhas, falha_de_fonte
from mcp_server_b3.core.exceptions import FonteIndisponivelError, ParametroInvalidoError
from mcp_server_b3.core.models import IndicadorMacro, TaxaDiaria

FONTE_BCB = "Banco Central (SGS)"


class BCBClient:
    """Lê as séries do SGS do Banco Central (a API não pede chave)."""

    CODIGO_CDI_DIARIO: ClassVar[int] = 12

    SERIES_PADRAO: ClassVar[dict[str, dict]] = {
        "SELIC": {"codigo": 432, "nome": "Taxa Selic Meta", "unidade": "% a.a."},
        "CDI": {"codigo": 4389, "nome": "Taxa CDI Acumulada", "unidade": "% a.a."},
        "IPCA_12M": {"codigo": 13522, "nome": "IPCA Acumulado 12 Meses", "unidade": "%"},
        "DOLAR_PTAX": {"codigo": 1, "nome": "Dólar Comercial (PTAX Venda)", "unidade": "R$"},
    }

    def __init__(self, timeout: int = 8):
        self.timeout = timeout
        # Janela de 120 dias até hoje, e não "ultimos/1": a Selic meta (432) vem preenchida até a próxima
        # reunião do Copom, então o último item teria data futura. 120 dias cobrem até o IPCA, que é mensal.
        self.base_url = (
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
            "?formato=json&dataInicial={inicio}&dataFinal={fim}"
        )

    def consultar_indicador(self, chave: str) -> IndicadorMacro:
        """Último valor da série (SELIC, CDI, IPCA_12M ou DOLAR_PTAX). Levanta erro se a chave não existe ou a API falhou."""
        chave_norm = chave.upper()
        meta = self.SERIES_PADRAO.get(chave_norm)
        if not meta:
            raise ParametroInvalidoError("indicador", "use um destes: SELIC, CDI, IPCA_12M, DOLAR_PTAX")

        hoje = date.today()
        url = self.base_url.format(
            codigo=meta["codigo"],
            inicio=(hoje - timedelta(days=120)).strftime("%d/%m/%Y"),
            fim=hoje.strftime("%d/%m/%Y"),
        )
        try:
            resp = requests.get(url, timeout=self.timeout)
            resp.raise_for_status()
            dados = resp.json()
            if not dados or not isinstance(dados, list):
                raise ValueError("resposta sem observações")
            item = dados[-1]
            if not isinstance(item, dict) or item.get("valor") in (None, ""):
                raise ValueError("observação sem valor")
            return IndicadorMacro(
                nome=meta["nome"],
                codigo_bcb=meta["codigo"],
                valor=float(item["valor"].replace(",", ".")),
                unidade=meta["unidade"],
                data_referencia=item["data"],
            )
        except Exception as exc:
            raise falha_de_fonte(FONTE_BCB, "consultar_indicador", exc, indicador=chave_norm) from exc

    def consultar_cdi_diario(self, inicio: date, fim: date) -> list[TaxaDiaria]:
        """Taxa diária do CDI (série 12) entre duas datas, da mais antiga para a mais recente. Pula os dias sem valor. Levanta erro se a API falhou ou não trouxe nenhum dia."""
        url = self.base_url.format(
            codigo=self.CODIGO_CDI_DIARIO,
            inicio=inicio.strftime("%d/%m/%Y"),
            fim=fim.strftime("%d/%m/%Y"),
        )
        try:
            resp = requests.get(url, timeout=self.timeout)
            resp.raise_for_status()
            dados = resp.json()
            if not dados or not isinstance(dados, list):
                raise ValueError("resposta sem observações")
            taxas = []
            for item in dados:
                valor = item.get("valor")
                if valor in (None, ""):
                    continue
                dia, mes, ano = item["data"].split("/")
                taxas.append(
                    TaxaDiaria(
                        data=f"{ano}-{mes}-{dia}",
                        taxa_dia_pct=float(str(valor).replace(",", ".")),
                    )
                )
            if not taxas:
                raise ValueError("resposta sem observações")
            return taxas
        except Exception as exc:
            raise falha_de_fonte(FONTE_BCB, "consultar_cdi_diario", exc, indicador="CDI_DIARIO") from exc

    def consultar_todos(self) -> tuple[list[IndicadorMacro], list[FonteIndisponivelError]]:
        """Consulta as 4 séries. Devolve as que responderam e as falhas das outras (cada falha traz a série em `detalhe`). Levanta erro só se todas falharem."""
        resultados = []
        falhas = []
        for chave in self.SERIES_PADRAO:
            try:
                resultados.append(self.consultar_indicador(chave))
            except FonteIndisponivelError as exc:
                nova = FonteIndisponivelError(exc.fonte, causa=exc.causa, retryable=exc.retryable, detalhe=chave)
                nova.__cause__ = exc.__cause__ or exc
                falhas.append(nova)

        if not resultados:
            agregado = agregar_falhas(falhas)
            detalhe = "; ".join(f"{f.detalhe}: {f.causa}" for f in falhas)
            raise FonteIndisponivelError(
                agregado.fonte,
                causa=agregado.causa,
                retryable=agregado.retryable,
                detalhe=f"As {len(self.SERIES_PADRAO)} séries falharam: {detalhe}",
            ) from falhas[0]
        return resultados, falhas
