import os
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from mcp_server_b3.services.market_service import MarketService
from mcp_server_b3.services.macro_service import MacroService
from mcp_server_b3.services.news_service import NewsService
from mcp_server_b3.tools.market_tools import register_market_tools
from mcp_server_b3.tools.macro_tools import register_macro_tools
from mcp_server_b3.tools.news_tools import register_news_tools


def create_server() -> FastMCP:
    """Cria e configura o servidor FastMCP com todas as ferramentas registradas."""
    load_dotenv()

    mcp = FastMCP(
        name="B3-Finance",
        instructions="Servidor MCP para dados financeiros, cotações e macroeconomia do Brasil (B3 e BCB).",
    )

    # Inicialização dos serviços (Level 2)
    market_service = MarketService()
    macro_service = MacroService()
    news_service = NewsService()

    # Registro das ferramentas (Level 3)
    register_market_tools(mcp, market_service)
    register_macro_tools(mcp, macro_service)
    register_news_tools(mcp, news_service)

    return mcp


def main():
    """Ponto de entrada para execução via stdio."""
    server = create_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
