FROM python:3.10-slim AS base

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY backend/ ./backend/
COPY alembic/ ./alembic/
COPY alembic.ini .
COPY data/clinic_info.json ./data/clinic_info.json

# Create directories
RUN mkdir -p data/vectordb

EXPOSE 8000

# Run migrations then start server
CMD ["sh", "-c", "python -m alembic upgrade head 2>/dev/null; cd backend && python -m uvicorn main:app --host 0.0.0.0 --port 8000"]
