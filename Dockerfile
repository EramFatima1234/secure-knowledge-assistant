
FROM python:3.12-slim

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy dependency files first for better build caching
COPY pyproject.toml uv.lock ./

# Install project dependencies
RUN uv sync --frozen --no-dev

# Copy application and knowledge documents
COPY src/ ./src/
COPY documents/ ./documents/

# Create persistent data directory
RUN mkdir -p /app/data

EXPOSE 8000

# Start the REST API by default
CMD ["uv", "run", "--no-sync", "uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000"]
