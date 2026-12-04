FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS web
WORKDIR /build
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 AD5X_DATA=/data AD5X_STATIC=/app/static
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock && mkdir -p /data/blobs && chown -R 1000:1000 /data
COPY services/api/ ./
COPY --from=web /build/dist /app/static
USER 1000:1000
RUN AD5X_DATA=/tmp/ad5x-build-test AD5X_BOOTSTRAP_SECRET=disposable-build-only-test python -c "from ad5x.main import create_app; create_app()" && rm -rf /tmp/ad5x-build-test
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready')"
CMD ["uvicorn","ad5x.main:create_app","--factory","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
