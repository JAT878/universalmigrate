FROM python:3.11-slim AS base

WORKDIR /app

# curl is required for the docker-compose healthcheck.
# pymssql, asyncpg, and cryptography all ship manylinux binary wheels
# so no C build tools or FreeTDS headers are needed.
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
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

ENTRYPOINT ["sh", "/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
