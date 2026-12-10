from datetime import date

import pytest

from mcp_server_b3.core.exceptions import FonteIndisponivelError, ParametroInvalidoError
from mcp_server_b3.core.models import Aviso, IndicadorMacro
from mcp_server_b3.services.macro_service import MacroService

SELIC = IndicadorMacro(nome="Selic", codigo_bcb=432, valor=14.75, unidade="% a.a.", data_referencia="2026-11-12")
CDI = IndicadorMacro(nome="CDI", codigo_bcb=12, valor=14.65, unidade="% a.a.", data_referencia="2026-11-12")


class FakeBCB:
    def __init__(self, indicador=None, erro=None, todos=None, falhas=None):
        self.indicador = indicador
        self.erro = erro
        self.todos = todos or []
        self.falhas = falhas or []

    def consultar_indicador(self, chave):
        if self.erro:
            raise self.erro
        return self.indicador

    def consultar_todos(self):
        return self.todos, self.falhas


def test_obter_indicador_devolve_o_indicador_do_client():
    assert MacroService(bcb_client=FakeBCB(indicador=SELIC)).obter_indicador("SELIC") == SELIC


def test_obter_indicador_propaga_parametro_invalido():
    erro = ParametroInvalidoError("indicador", "use um destes: SELIC, CDI, IPCA_12M, DOLAR_PTAX")
    with pytest.raises(ParametroInvalidoError):
        MacroService(bcb_client=FakeBCB(erro=erro)).obter_indicador("XPTO")


def test_obter_indicador_propaga_fonte_indisponivel():
    erro = FonteIndisponivelError("Banco Central (SGS)", causa="timeout", retryable=True)
    with pytest.raises(FonteIndisponivelError) as info:
        MacroService(bcb_client=FakeBCB(erro=erro)).obter_indicador("SELIC")
    assert info.value.retryable is True


def test_taxas_principais_devolve_indicadores_sem_avisos_quando_tudo_responde():
    servico = MacroService(bcb_client=FakeBCB(todos=[SELIC, CDI]))
    assert servico.obter_taxas_principais() == ([SELIC, CDI], [])


def test_taxas_principais_com_serie_caida_devolve_aviso_com_a_serie():
    falha = FonteIndisponivelError("Banco Central (SGS)", causa="timeout", retryable=True, detalhe="SELIC")
    servico = MacroService(bcb_client=FakeBCB(todos=[CDI], falhas=[falha]))

    indicadores, avisos = servico.obter_taxas_principais()

    assert indicadores == [CDI]
    assert len(avisos) == 1
    assert isinstance(avisos[0], Aviso)
    assert avisos[0].causa == "timeout"
    assert avisos[0].retryable is True
    assert "SELIC" in avisos[0].detalhe


class FakeBCBCDI:
    def __init__(self):
        self.janela = None

    def consultar_cdi_diario(self, inicio, fim):
        self.janela = (inicio, fim)
        return []


def test_cdi_diario_calcula_a_janela_do_periodo():
    fake = FakeBCBCDI()

    MacroService(bcb_client=fake).obter_cdi_diario("1y", hoje=date(2026, 12, 9))

    inicio, fim = fake.janela
    assert inicio == date(2025, 12, 8)
    assert fim == date(2026, 12, 9)


def test_cdi_diario_com_periodo_invalido():
    with pytest.raises(ParametroInvalidoError) as info:
        MacroService(bcb_client=FakeBCBCDI()).obter_cdi_diario("2w")

    assert "1y" in str(info.value)
