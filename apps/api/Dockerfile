FROM python:3.11-slim AS base

WORKDIR /app

# System deps:
#   gcc + libfreetds-dev  → pymssql (needs FreeTDS C lib at compile time)
#   libpq-dev             → asyncpg / psycopg2 wheel builds (optional, belt-and-braces)
#   curl                  → used by Docker healthcheck
# Purge build deps in the same layer to keep image small.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        gcc \
        libfreetds-dev \
        libpq-dev \
        curl && \
    rm -rf /var/lib/apt/lists/*

# Install Python dependencies separately for layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Non-root user; make entrypoint executable
RUN useradd -m -u 1000 appuser && \
    chown -R appuser /app && \
    chmod +x /app/entrypoint.sh
USER appuser

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
