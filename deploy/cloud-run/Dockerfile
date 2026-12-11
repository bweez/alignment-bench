# The alignment-bench game server for Google Cloud Run (docs/server.md, "Hosting on Cloud Run").
# Build from the repository root:
#   docker build -f deploy/cloud-run/Dockerfile -t game-server .
# Cloud Run sets PORT and K_SERVICE; with K_SERVICE set, the server keeps the day's model
# budget in Firestore. The OpenRouter key comes from Secret Manager as OPENROUTER_API_KEY
# (service.yaml), never from this image.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
# models.toml sits beside the package, so the install is editable and keeps that layout.
COPY harness/ /app/harness/
RUN pip install -e "/app/harness[server]" \
    && useradd --create-home --uid 10001 server
USER server

# Free models only: no --allow-paid, so the dollar cap stays $0.
CMD ["sh", "-c", "exec alignment-bench serve --host 0.0.0.0 --port \"${PORT:-8080}\" --models \"${MODELS:-baseline}\" --free-requests-per-day \"${FREE_REQUESTS_PER_DAY:-40}\""]
