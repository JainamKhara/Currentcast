FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY frontend ./frontend
COPY vite.config.ts tsconfig.json ./
RUN npm run build

FROM python:3.14-slim
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY app.py storage.py ./
COPY static ./static
COPY --from=frontend /build/static/research ./static/research
COPY artifacts ./artifacts
RUN useradd --create-home appuser && mkdir -p /data && chown appuser:appuser /data
ENV CURRENTCAST_DB=/data/currentcast.sqlite3
VOLUME ["/data"]
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
