from dataclasses import dataclass

from mcp_server_b3.core.exceptions import FonteIndisponivelError
from mcp_server_b3.core.logs import registrar_erro

_TIPOS_RESPOSTA_INVALIDA = (ValueError, KeyError, TypeError)


@dataclass(frozen=True)
class ClasseErro:
    """Causa de uma falha de fonte e se vale tentar de novo."""
    causa: str
    retryable: bool


def _codigo_http(exc: BaseException) -> int | None:
    """Código HTTP do próprio erro ou da resposta anexada a ele."""
    for origem in (exc, getattr(exc, "response", None)):
        codigo = getattr(origem, "status_code", None)
        if isinstance(codigo, int):
            return codigo
    return None


def _codigo_newsapi(exc: BaseException) -> str | None:
    """Código de erro que a NewsAPI guarda em exc.exception, sem HTTP."""
    corpo = getattr(exc, "exception", None)
    if isinstance(corpo, dict) and isinstance(corpo.get("code"), str):
        return corpo["code"]
    return None


def classificar_excecao(exc: BaseException) -> ClasseErro:
    """Classifica pelo código HTTP, depois pelo nome da classe e por último pelo tipo."""
    codigo = _codigo_http(exc)
    if codigo is not None:
        if codigo in (401, 403):
            return ClasseErro("autenticacao", False)
        if codigo == 429:
            return ClasseErro("limite_de_taxa", True)
        if codigo >= 500:
            return ClasseErro("http_5xx", True)
        if 400 <= codigo < 500:
            return ClasseErro("requisicao_invalida", False)

    codigo_newsapi = _codigo_newsapi(exc)
    if codigo_newsapi is not None:
        if codigo_newsapi.lower().startswith("apikey"):
            return ClasseErro("autenticacao", False)
        if codigo_newsapi.lower() == "ratelimited":
            return ClasseErro("limite_de_taxa", True)

    nome = type(exc).__name__.lower()
    if "apikey" in nome or "forbidden" in nome or "unauthorized" in nome:
        return ClasseErro("autenticacao", False)
    if "ratelimit" in nome:
        return ClasseErro("limite_de_taxa", True)
    if "timeout" in nome:
        return ClasseErro("timeout", True)
    if any(trecho in nome for trecho in ("connection", "connect", "dns", "gaierror")):
        return ClasseErro("conexao", True)

    if isinstance(exc, _TIPOS_RESPOSTA_INVALIDA):
        return ClasseErro("resposta_invalida", False)
    return ClasseErro("desconhecido", False)


def e_nao_encontrado(exc: BaseException) -> bool:
    """True quando o erro traz HTTP 404."""
    return _codigo_http(exc) == 404


def falha_de_fonte(fonte: str, operacao: str, exc: BaseException, **contexto) -> FonteIndisponivelError:
    """Classifica a exceção, registra o erro em log e devolve a exceção do servidor."""
    classe = classificar_excecao(exc)
    erro = FonteIndisponivelError(fonte, causa=classe.causa, retryable=classe.retryable)
    registrar_erro(erro, operacao=operacao, tipo_original=type(exc).__name__, **contexto)
    return erro


def agregar_falhas(falhas: list[FonteIndisponivelError]) -> FonteIndisponivelError:
    """Junta as falhas de várias fontes numa só, com fontes na ordem em que apareceram."""
    fontes = list(dict.fromkeys(f.fonte for f in falhas))
    causas = sorted({f.causa for f in falhas})
    return FonteIndisponivelError(
        " e ".join(fontes),
        causa=", ".join(causas),
        retryable=any(f.retryable for f in falhas),
        detalhe="; ".join(f"{f.fonte}: {f.causa}" for f in falhas),
    )
