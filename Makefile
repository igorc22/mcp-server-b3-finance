# Atalhos do projeto. Uso: make <alvo>   (ex: make test, make run, make run-stdio)

.DEFAULT_GOAL := help
.PHONY: help install install-notebooks test lint check run run-stdio inspector notebook notebook-executar docker-build docker-up docker-down docker-logs clean

help:
	@echo Alvos disponiveis:
	@echo   make install            - instala as dependencias com uv sync, grupo dev incluido
	@echo   make install-notebooks  - instala tambem o grupo notebooks, so para rodar o notebook
	@echo   make test               - roda todos os testes, mockados e sem chamar API real
	@echo   make lint               - ruff check em src e tests
	@echo   make check              - sobe o servidor em memoria e lista as tools registradas
	@echo   make run                - servidor HTTP em http://127.0.0.1:8000/mcp, com /health
	@echo   make run-stdio          - servidor por stdio, para clientes que abrem o processo
	@echo   make inspector          - abre o inspetor oficial do MCP, precisa de Node
	@echo   make notebook           - abre o Jupyter, precisa do grupo notebooks
	@echo   make notebook-executar  - executa o notebook de ponta a ponta, usa a rede e as chaves do .env
	@echo   make docker-build       - builda a imagem mcp-server-b3
	@echo   make docker-up          - sobe o servidor num container em http://localhost:8000/mcp, em segundo plano
	@echo   make docker-down        - para e remove o container
	@echo   make docker-logs        - acompanha os logs JSON do container
	@echo   make clean              - apaga os caches __pycache__, .pytest_cache e .ruff_cache

install:
	uv sync

install-notebooks:
	uv sync --group notebooks

test:
	uv run pytest -q

lint:
	uv run ruff check src tests

check:
	uv run python -c "import asyncio; from mcp_server_b3.server import create_server; print(sorted(t.name for t in asyncio.run(create_server().list_tools())))"

run:
	uv run mcp-server-b3

# Variavel exportada so para este alvo: funciona no Git Bash e no cmd. Por stdio, nada vai para o stdout alem do protocolo
run-stdio: export MCP_TRANSPORT = stdio
run-stdio:
	uv run mcp-server-b3

inspector:
	npx @modelcontextprotocol/inspector uv run mcp-server-b3

notebook:
	uv run jupyter notebook notebooks/01_testando_o_mcp.ipynb

notebook-executar:
	uv run jupyter nbconvert --to notebook --execute --inplace notebooks/01_testando_o_mcp.ipynb

docker-build:
	docker build -t mcp-server-b3 .

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f mcp

clean:
	uv run python -c "import pathlib, shutil; [shutil.rmtree(p, ignore_errors=True) for p in [*pathlib.Path('.').rglob('__pycache__'), pathlib.Path('.pytest_cache'), pathlib.Path('.ruff_cache')] if '.venv' not in p.parts]"
