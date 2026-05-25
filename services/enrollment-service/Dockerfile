FROM python:3.11-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY ../../shared /shared

COPY pyproject.toml .
COPY app ./app

RUN uv pip install --system -e /shared && \
    uv pip install --system -e .

EXPOSE 8003

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]
