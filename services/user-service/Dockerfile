FROM python:3.11-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Install shared library first
COPY shared /shared

COPY services/user-service/pyproject.toml .
COPY services/user-service/app ./app

RUN uv pip install --system -e /shared && \
    uv pip install --system -e .

EXPOSE 8001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
