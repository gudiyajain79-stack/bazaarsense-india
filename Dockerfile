# Multi-stage production Dockerfile for FREE cloud deployment (Render / Railway / Fly.io)
# Stage 1: Build React + Vite + Tailwind frontend
FROM node:22-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: Python 3.11 FastAPI backend + Tesseract OCR (Linux fallback for Screenshot Scanner!)
FROM python:3.11-slim AS runtime
WORKDIR /app

# Install Tesseract OCR for Linux screenshot scanning (Apple Vision is auto-used on macOS!)
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    libtesseract-dev \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/app /app/backend/app
COPY CHART_GUIDE.md /app/CHART_GUIDE.md
COPY --from=frontend-build /app/frontend/dist /app/frontend/dist

RUN mkdir -p /app/backend/data

ENV PORT=8000
ENV PYTHONUNBUFFERED=1
ENV ENABLE_FINANCEDATABASE=0
ENV MALLOC_ARENA_MAX=2
ENV OMP_NUM_THREADS=1
ENV OPENBLAS_NUM_THREADS=1
EXPOSE 8000

WORKDIR /app/backend
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
