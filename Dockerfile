# Multi-stage full-stack build for Render (single web service, same-origin API + React UI).
# Cloud container ships WITHOUT local webcam/model weights (manual chips + live Sarvam AI).

FROM node:22-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_HOST=0.0.0.0

WORKDIR /app
COPY requirements-cloud.txt ./
RUN pip install --upgrade pip && pip install -r requirements-cloud.txt

COPY src/ ./src/
COPY data/metadata/ ./data/metadata/
COPY assets/ ./assets/
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn src.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
