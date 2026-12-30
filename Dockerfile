# Packages Wayhall. Build from the repository root: docker build -t wayhall .
FROM python:3.13-slim-bookworm AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# Web search calls the AWS CLI (see shared/providers/aws/web_search.py).
FROM public.ecr.aws/aws-cli/aws-cli:2.42.3 AS awscli

FROM python:3.13-slim-bookworm
COPY --from=awscli /usr/local/aws-cli /usr/local/aws-cli
RUN ln -s /usr/local/aws-cli/v2/current/bin/aws /usr/local/bin/aws \
    && useradd --create-home --uid 10001 app \
    && install -d -o app -g app /data
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY --from=dependencies /app/.venv /app/.venv
COPY . .
USER app
CMD ["python", "run.py", "wayhall"]
