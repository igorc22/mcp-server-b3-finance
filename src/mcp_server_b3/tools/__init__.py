"""Level 3: registro das tools MCP."""

from mcp_server_b3.tools.macro_tools import register_macro_tools
from mcp_server_b3.tools.market_tools import register_market_tools
from mcp_server_b3.tools.news_tools import register_news_tools
from mcp_server_b3.tools.risk_tools import register_risk_tools
from mcp_server_b3.tools.web_tools import register_web_tools

__all__ = ["register_macro_tools", "register_market_tools", "register_news_tools", "register_risk_tools", "register_web_tools"]
