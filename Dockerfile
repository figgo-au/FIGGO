# CareTide v1, as one container: the React front end is built in the first stage and
# served by FastAPI from the second, which also runs the publishing scheduler. Run exactly
# one copy (see config.SCHEDULER_ENABLED), with a persistent volume mounted at /data for
# uploaded photos and rendered post images.

FROM node:22-slim AS frontend
WORKDIR /build
COPY v1/frontend/package.json v1/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY v1/frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    V1_DATA_DIR=/data
WORKDIR /app/v1
COPY v1/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY v1/ ./
COPY --from=frontend /build/dist ./frontend/dist
EXPOSE 8000
# --proxy-headers: behind the host's HTTPS proxy, so links and cookies see https.
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
