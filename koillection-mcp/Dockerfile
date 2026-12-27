# Build from this directory:
#   docker build -t koillection-mcp:local .
FROM python:3.12-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

RUN uv sync --frozen --no-dev --no-editable

ENV MCP_TRANSPORT=streamable-http
ENV MCP_HOST=0.0.0.0
ENV MCP_PORT=8767
ENV KOILLECTION_MCP_LOG_FILE=/var/log/koillection-mcp/calls.jsonl

RUN mkdir -p /var/log/koillection-mcp

EXPOSE 8767

# Secrets via env only. Do not mount the Docker socket.
CMD ["uv", "run", "koillection-mcp"]
