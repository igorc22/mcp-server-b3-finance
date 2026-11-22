import os

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from mcp_server_b3.core.logs import configurar_logs
from mcp_server_b3.services.macro_service import MacroService
from mcp_server_b3.services.market_service import MarketService
from mcp_server_b3.services.news_service import NewsService
from mcp_server_b3.services.risco_service import RiscoService
from mcp_server_b3.services.web_service import WebService
from mcp_server_b3.tools.macro_tools import register_macro_tools
from mcp_server_b3.tools.market_tools import register_market_tools
from mcp_server_b3.tools.news_tools import register_news_tools
from mcp_server_b3.tools.risk_tools import register_risk_tools
from mcp_server_b3.tools.web_tools import register_web_tools

TRANSPORTES = ("stdio", "streamable-http")


def configuracao_de_transporte() -> tuple[str, str, int]:
    """Lê MCP_TRANSPORT, MCP_SERVER_HOST e MCP_SERVER_PORT. Padrão: streamable-http em 127.0.0.1:8000."""
    transporte = os.getenv("MCP_TRANSPORT", "streamable-http").strip().lower()
    if transporte not in TRANSPORTES:
        raise ValueError(f"MCP_TRANSPORT inválido: '{transporte}'. Use um destes: {', '.join(TRANSPORTES)}.")
    host = os.getenv("MCP_SERVER_HOST", "127.0.0.1").strip()
    try:
        porta = int(os.getenv("MCP_SERVER_PORT", "8000"))
    except ValueError as exc:
        raise ValueError("MCP_SERVER_PORT inválida: use um número inteiro, como 8000.") from exc
    return transporte, host, porta


def create_server() -> FastMCP:
    """Cria os serviços, registra as tools e devolve o FastMCP pronto para rodar."""
    load_dotenv()
    configurar_logs()
    _, host, porta = configuracao_de_transporte()

    mcp = FastMCP(
        name="B3-Finance",
        instructions="Servidor MCP para dados financeiros, cotações e macroeconomia do Brasil (B3 e BCB).",
        host=host,
        port=porta,
    )

    @mcp.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> JSONResponse:
        """Resposta para o healthcheck do Docker. Só existe no transporte HTTP."""
        return JSONResponse({"status": "ok"})

    market_service = MarketService()
    macro_service = MacroService()
    news_service = NewsService()
    risco_service = RiscoService()
    web_service = WebService()

    register_market_tools(mcp, market_service)
    register_macro_tools(mcp, macro_service)
    register_news_tools(mcp, news_service)
    register_risk_tools(mcp, risco_service)
    register_web_tools(mcp, web_service)

    return mcp


def main():
    """Sobe o servidor no transporte de MCP_TRANSPORT (HTTP por padrão) e fica esperando o cliente MCP."""
    server = create_server()
    transporte, _, _ = configuracao_de_transporte()
    server.run(transport=transporte)


if __name__ == "__main__":
    main()
