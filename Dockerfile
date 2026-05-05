FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

# Copy dependency specs and install third-party dependencies first.
# Project source is copied later and installed in a second sync step.
COPY pyproject.toml uv.lock ./
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl build-essential \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --upgrade pip \
    && pip install uv \
    && uv sync --frozen --no-install-project

# Copy application source
COPY . /app
RUN uv sync --frozen

EXPOSE 8000

# Run without an additional sync at startup (already synced during build)
CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
