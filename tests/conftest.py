import pytest


@pytest.fixture(autouse=True)
def _sem_dotenv_real(monkeypatch):
    # create_server() chama load_dotenv(); sem isso, o .env do usuário muda os testes e as chaves vazam para o ambiente
    monkeypatch.setattr("mcp_server_b3.server.load_dotenv", lambda *a, **k: False)


@pytest.fixture(autouse=True)
def _sem_log_level_do_shell(monkeypatch):
    # configurar_logs() lê LOG_LEVEL; um valor exportado no terminal esconderia os avisos que os testes esperam ver
    monkeypatch.delenv("LOG_LEVEL", raising=False)
