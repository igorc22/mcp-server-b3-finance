import json
import logging
import os
import sys
from datetime import UTC, datetime

from mcp_server_b3.core.exceptions import B3MCPError

LOGGER_NAME = "mcp_server_b3"


class _FormatadorJson(logging.Formatter):
    """Escreve cada evento como uma linha JSON."""

    def format(self, record: logging.LogRecord) -> str:
        dados = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "nivel": record.levelname,
            "evento": record.getMessage(),
        }
        for chave, valor in getattr(record, "campos", {}).items():
            dados.setdefault(chave, valor)
        return json.dumps(dados, ensure_ascii=False, default=str)


def configurar_logs(nivel: str | None = None) -> None:
    """Liga o log JSON em stderr. Chamar de novo substitui o handler anterior."""
    if nivel is None:
        nivel = os.getenv("LOG_LEVEL")
    valor = logging.getLevelName((nivel or "INFO").strip().upper())
    if not isinstance(valor, int):
        valor = logging.INFO

    logger = logging.getLogger(LOGGER_NAME)
    for handler_antigo in logger.handlers[:]:
        logger.removeHandler(handler_antigo)

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(_FormatadorJson())
    logger.addHandler(handler)
    logger.setLevel(valor)
    logger.propagate = False


def registrar_evento(nivel: int, evento: str, **campos) -> None:
    """Registra um evento com campos extras em uma linha JSON."""
    logging.getLogger(LOGGER_NAME).log(nivel, evento, extra={"campos": campos})


def registrar_erro(exc: B3MCPError, **contexto) -> None:
    """Registra um erro do servidor. Erro sem retry sai como ERROR, pois pede ação humana."""
    campos = {"tipo_erro": exc.tipo, "retryable": exc.retryable}
    if hasattr(exc, "causa"):
        campos["causa"] = exc.causa
    if hasattr(exc, "fonte"):
        campos["fonte"] = exc.fonte
    campos.update(contexto)
    nivel = logging.WARNING if exc.retryable else logging.ERROR
    registrar_evento(nivel, "erro", **campos)
