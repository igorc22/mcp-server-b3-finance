from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.models import Aviso


def test_aviso_de_erro_copia_os_campos():
    aviso = Aviso.de_erro(FonteIndisponivelError("Brapi", "timeout", True, "x"))

    assert aviso.fonte == "Brapi"
    assert aviso.causa == "timeout"
    assert aviso.retryable is True
    assert aviso.detalhe == "x"


def test_aviso_de_erro_sem_detalhe_fica_none():
    aviso = Aviso.de_erro(FonteIndisponivelError("Brapi", "timeout", True))

    assert aviso.detalhe is None
