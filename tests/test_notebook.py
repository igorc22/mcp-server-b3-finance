import re
from pathlib import Path

import nbformat

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "01_testando_o_mcp.ipynb"
PROIBIDOS = (chr(0x2014), chr(0x2713), chr(0x2717))
PADRAO_CHAVE = re.compile(r"(TAVILY_API_KEY|NEWS_API_KEY|BRAPI_TOKEN)=\S+")


def _notebook():
    return nbformat.read(NOTEBOOK, as_version=4)


def _texto_das_saidas(celula):
    partes = []
    for saida in celula.get("outputs", []):
        if "text" in saida:
            partes.append(str(saida["text"]))
        dados = saida.get("data", {})
        if "text/plain" in dados:
            partes.append(str(dados["text/plain"]))
    return "\n".join(partes)


def test_notebook_e_valido():
    nbformat.validate(_notebook())


def test_primeira_celula_de_codigo_acha_a_raiz_e_carrega_env():
    nb = _notebook()
    primeira = next(c for c in nb.cells if c.cell_type == "code")
    assert "pyproject.toml" in primeira.source
    assert "load_dotenv" in primeira.source


def test_sem_travessao_nem_simbolos_proibidos():
    for celula in _notebook().cells:
        for simbolo in PROIBIDOS:
            assert simbolo not in celula.source


def test_nao_vaza_chave():
    for celula in _notebook().cells:
        if celula.cell_type == "code":
            assert not PADRAO_CHAVE.search(_texto_das_saidas(celula))


def test_tem_secao_o_que_observar():
    assert any(
        c.cell_type == "markdown" and "## O que observar" in c.source
        for c in _notebook().cells
    )


def test_sem_erro_gravado():
    for celula in _notebook().cells:
        for saida in celula.get("outputs", []):
            assert saida.get("output_type") != "error"
