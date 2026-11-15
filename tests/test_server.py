import json
import logging

import pytest

from mcp_server_b3.core.logs import registrar_evento
from mcp_server_b3.server import configuracao_de_transporte, create_server


def test_create_server_configura_logs(capsys):
    create_server()
    assert capsys.readouterr().out == ""

    registrar_evento(logging.WARNING, "ping")
    captured = capsys.readouterr()
    assert captured.out == ""
    ultima = json.loads(captured.err.splitlines()[-1])
    assert ultima["evento"] == "ping"
    assert ultima["nivel"] == "WARNING"


def test_padrao_e_http_no_localhost_e_o_ambiente_muda(monkeypatch):
    for variavel in ("MCP_TRANSPORT", "MCP_SERVER_HOST", "MCP_SERVER_PORT"):
        monkeypatch.delenv(variavel, raising=False)
    assert configuracao_de_transporte() == ("streamable-http", "127.0.0.1", 8000)

    monkeypatch.setenv("MCP_TRANSPORT", "STDIO")
    monkeypatch.setenv("MCP_SERVER_HOST", "0.0.0.0")
    monkeypatch.setenv("MCP_SERVER_PORT", "9000")
    assert configuracao_de_transporte() == ("stdio", "0.0.0.0", 9000)


@pytest.mark.parametrize(
    "variavel, valor, trecho",
    [("MCP_TRANSPORT", "websocket", "stdio"), ("MCP_SERVER_PORT", "oito mil", "número inteiro")],
)
def test_configuracao_invalida_diz_o_que_aceita(monkeypatch, variavel, valor, trecho):
    monkeypatch.setenv(variavel, valor)

    with pytest.raises(ValueError, match=trecho):
        configuracao_de_transporte()


@pytest.mark.filterwarnings("ignore:Using `httpx` with `starlette.testclient`")
def test_http_responde_health_e_o_initialize_do_mcp(monkeypatch):
    from starlette.testclient import (
        TestClient,  # importado aqui: o import emite um aviso de depreciação
    )

    monkeypatch.delenv("MCP_SERVER_HOST", raising=False)
    servidor = create_server()

    with TestClient(servidor.streamable_http_app(), base_url="http://localhost:8000") as cliente:
        assert cliente.get("/health").json() == {"status": "ok"}
        resposta = cliente.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
            },
            headers={"Accept": "application/json, text/event-stream"},
        )

    assert resposta.status_code == 200
    assert "B3-Finance" in resposta.text
