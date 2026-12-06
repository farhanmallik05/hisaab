FROM node:22-slim AS console-builder
WORKDIR /app/console
COPY console/package.json console/package-lock.json ./
RUN npm ci
COPY console/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app

RUN apt-get update \
  && apt-get install -y --no-install-recommends curl ca-certificates gnupg \
  && mkdir -p /etc/apt/keyrings \
  && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
  && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_22.x nodistro main" > /etc/apt/sources.list.d/nodesource.list \
  && apt-get update \
  && apt-get install -y --no-install-recommends nodejs \
  && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md LICENSE ./
COPY config ./config
COPY data ./data
COPY engine ./engine
COPY api ./api
COPY .cache ./.cache
COPY eval/results ./eval/results
COPY docs/sie_smoke.md ./docs/sie_smoke.md
COPY scripts/start_all.sh ./scripts/start_all.sh
COPY --from=console-builder /app/console ./console

RUN pip install --no-cache-dir -e . \
  && sed -i 's/\r$//' /app/scripts/start_all.sh \
  && chmod +x /app/scripts/start_all.sh

ENV NODE_ENV=production \
    SIE_CACHE_ONLY=1 \
    DEMO_MODE=1 \
    DB_PATH=/tmp/hisaab.db \
    UPLOADS_DIR=/tmp/uploads \
    API_URL=http://127.0.0.1:8000

EXPOSE 3000 7860 8000
CMD ["/app/scripts/start_all.sh"]
