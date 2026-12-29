# Multi-stage full-stack build for Render (single web service, same-origin API + React UI).
# Cloud browser extracts landmarks locally; private classifier is mounted only at runtime.

FROM node:22-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN mkdir -p public/vision-assets /tmp/mediapipe && \
    npm pack @mediapipe/tasks-vision@0.10.21 --pack-destination /tmp/mediapipe && \
    tar -xzf /tmp/mediapipe/mediapipe-tasks-vision-0.10.21.tgz -C /tmp/mediapipe && \
    cp -r /tmp/mediapipe/package/vision_bundle.mjs /tmp/mediapipe/package/wasm public/vision-assets/ && \
    node scripts/fetch-vision-models.mjs
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_HOST=0.0.0.0 \
    CAMERA_MODE=browser \
    MODEL_DIR=/etc/secrets

WORKDIR /app
COPY requirements-cloud.txt ./
RUN pip install --upgrade pip && pip install -r requirements-cloud.txt

COPY src/ ./src/
COPY data/metadata/ ./data/metadata/
COPY assets/ ./assets/
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn src.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --ws-max-size 16384"]
