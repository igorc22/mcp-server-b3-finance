import json
import logging

from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.logs import configurar_logs, registrar_erro, registrar_evento


def _linhas(err: str) -> list[dict]:
    return [json.loads(linha) for linha in err.splitlines() if linha.strip()]


def test_registrar_evento_escreve_json_em_stderr(capsys):
    configurar_logs()
    registrar_evento(logging.WARNING, "falha_de_fonte", fonte="Brapi", causa="timeout", retryable=True)
    captured = capsys.readouterr()
    assert captured.out == ""
    ultima = _linhas(captured.err)[-1]
    assert ultima["evento"] == "falha_de_fonte"
    assert ultima["nivel"] == "WARNING"
    assert ultima["retryable"] is True
    assert "ts" in ultima


def test_configurar_logs_nao_duplica_linhas(capsys):
    configurar_logs()
    configurar_logs()
    registrar_evento(logging.INFO, "teste")
    assert len(_linhas(capsys.readouterr().err)) == 1


def test_log_level_do_ambiente(capsys, monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    configurar_logs()
    registrar_evento(logging.WARNING, "ignorado")
    assert capsys.readouterr().err == ""


def test_nivel_invalido_vira_info(capsys, monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "banana")
    configurar_logs()
    registrar_evento(logging.INFO, "visivel")
    linhas = _linhas(capsys.readouterr().err)
    assert len(linhas) == 1 and linhas[0]["evento"] == "visivel"


def test_registrar_erro_usa_campos_da_excecao(capsys):
    configurar_logs()
    registrar_erro(FonteIndisponivelError("Brapi", "timeout", True), operacao="buscar_cotacao", ticker="PETR4")
    registro = _linhas(capsys.readouterr().err)[-1]
    assert registro["tipo_erro"] == "fonte_indisponivel"
    assert registro["causa"] == "timeout"
    assert registro["retryable"] is True
    assert registro["fonte"] == "Brapi"
    assert registro["operacao"] == "buscar_cotacao"
    assert registro["ticker"] == "PETR4"
    assert registro["nivel"] == "WARNING"


def test_registrar_erro_sem_retry_e_nivel_error(capsys):
    configurar_logs()
    registrar_erro(FonteIndisponivelError("Brapi", "autenticacao", False))
    registro = _linhas(capsys.readouterr().err)[-1]
    assert registro["retryable"] is False
    assert registro["nivel"] == "ERROR"


def test_campo_do_chamador_nao_troca_ts_nem_nivel(capsys):
    configurar_logs()
    logging.getLogger("mcp_server_b3").info("evento_real", extra={"campos": {"ts": "falso", "nivel": "falso"}})
    registro = _linhas(capsys.readouterr().err)[-1]
    assert registro["evento"] == "evento_real"
    assert registro["nivel"] == "INFO"
    assert registro["ts"] != "falso"
