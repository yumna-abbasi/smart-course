FROM python:3.11-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY shared /shared

COPY services/orchestration-service/pyproject.toml .
COPY services/orchestration-service/app ./app

RUN uv pip install --system -e /shared && \
    uv pip install --system -e .

CMD ["python", "-m", "app.main"]
