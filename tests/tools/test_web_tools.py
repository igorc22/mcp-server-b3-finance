import asyncio

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server_b3.core.exceptions import ParametroInvalidoError
from mcp_server_b3.core.models import ResultadoBusca, ResultadoWeb
from mcp_server_b3.tools.web_tools import register_web_tools


class ServiceWebFalso:
    def __init__(self):
        self.chamadas = []

    def buscar(self, consulta, limite=5):
        self.chamadas.append((consulta, limite))
        if not consulta.strip():
            raise ParametroInvalidoError("consulta", "informe o que quer pesquisar")
        resultado = ResultadoBusca(
            resposta="O lucro caiu por causa do câmbio.",
            resultados=[ResultadoWeb(titulo="Notícia", trecho="texto", dominio="valor.globo.com", url="https://valor.globo.com/x")],
        )
        return resultado, []


def test_search_web_devolve_dados_e_avisos():
    mcp = FastMCP("t")
    servico = ServiceWebFalso()
    register_web_tools(mcp, servico)

    _, corpo = asyncio.run(mcp.call_tool("search_web", {"consulta": "por que o lucro da WEG caiu no 3T26?", "limite": 2}))

    assert set(corpo) == {"dados", "avisos"}
    assert corpo["dados"]["resposta"] == "O lucro caiu por causa do câmbio."
    assert corpo["dados"]["resultados"][0]["dominio"] == "valor.globo.com"
    assert corpo["avisos"] == []
    assert servico.chamadas == [("por que o lucro da WEG caiu no 3T26?", 2)]


def test_search_web_com_consulta_vazia_chega_como_erro_claro():
    mcp = FastMCP("t")
    register_web_tools(mcp, ServiceWebFalso())

    with pytest.raises(ToolError) as info:
        asyncio.run(mcp.call_tool("search_web", {"consulta": "   "}))

    assert "consulta" in str(info.value)
