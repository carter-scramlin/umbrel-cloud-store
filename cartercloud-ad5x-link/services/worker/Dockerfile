FROM mugenoesis/trident:0.9.0@sha256:64c17bd5161ed425a6f3c07fb0beb83913131ca4d8efa8efc3f899a050dec764
USER 0:0
WORKDIR /opt/link
COPY requirements.lock ./
RUN python3 -m venv /opt/link/venv && /opt/link/venv/bin/pip install --no-cache-dir -r requirements.lock && chmod -R a+rX /opt/orcaslicer
COPY services/worker/main.py ./
USER 1000:1000
ENV HOME=/tmp AD5X_BLOBS=/inputs
EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s CMD /opt/link/venv/bin/python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health')"
ENTRYPOINT ["/opt/link/venv/bin/uvicorn","main:app","--host","0.0.0.0","--port","8001","--no-access-log","--no-proxy-headers"]
