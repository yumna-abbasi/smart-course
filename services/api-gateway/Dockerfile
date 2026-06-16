FROM python:3.11-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY shared /shared

COPY services/api-gateway/pyproject.toml .
COPY services/api-gateway/app ./app

RUN uv pip install --system -e /shared && \
    uv pip install --system -e .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
