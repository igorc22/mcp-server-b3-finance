from mcp_server_b3.clients.web_client import WebClient
from mcp_server_b3.core.exceptions import ParametroInvalidoError
from mcp_server_b3.core.models import Aviso, ResultadoBusca

LIMITE_MIN_RESULTADOS = 1
LIMITE_MAX_RESULTADOS = 20


class WebService:
    """Busca na web para perguntas abertas, como 'por que o lucro caiu no 3T26?'."""

    def __init__(self, web_client: WebClient | None = None):
        self.client = web_client or WebClient()

    def buscar(self, consulta: str, limite: int = 5) -> tuple[ResultadoBusca, list[Aviso]]:
        """Resposta curta e páginas para a consulta. Uma fonte só: se ela falhar, o erro sobe e não vira aviso."""
        s_consulta = (consulta or "").strip()
        if not s_consulta:
            raise ParametroInvalidoError("consulta", "informe o que quer pesquisar, como 'lucro da WEG no 3T26'")
        if not LIMITE_MIN_RESULTADOS <= limite <= LIMITE_MAX_RESULTADOS:
            raise ParametroInvalidoError("limite", f"use um número de {LIMITE_MIN_RESULTADOS} a {LIMITE_MAX_RESULTADOS}")
        return self.client.buscar(s_consulta, limite=limite), []
