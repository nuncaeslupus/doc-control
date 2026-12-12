# doc-control MCP server over stdio, file engine only (the live engine needs Word or
# LibreOffice on the host, so here it answers ENGINE_UNAVAILABLE).
#   docker build -t doc-control .
#   docker run -i --rm -v "$PWD:/work" doc-control
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /src
COPY pyproject.toml README.md LICENSE* ./
COPY src ./src
RUN pip install --no-compile . && rm -rf /src

RUN useradd --create-home --uid 1000 app
USER app
WORKDIR /work

ENTRYPOINT ["doc-control"]
CMD ["mcp"]
