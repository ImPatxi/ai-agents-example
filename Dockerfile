# Etapa 1: compila la interfaz web (React) a ficheros estáticos.
FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY ui ./
RUN mkdir -p /src/staff_agent && npm run build

# Etapa 2: API en Python, que sirve también la interfaz.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY --from=ui /src/staff_agent/static ./src/staff_agent/static
COPY data ./data
RUN uv sync --frozen --no-dev --no-editable && useradd --system --uid 10001 agente
ENV PATH="/app/.venv/bin:$PATH" DATA_DIR=/app/data
USER agente
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "staff_agent.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
