FROM python:3.12-slim AS builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r /app/requirements.txt

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home appuser
WORKDIR /app
COPY --from=builder /install /usr/local
COPY . /app
RUN mkdir -p /app/models_store && chown -R appuser:appuser /app \
    && chmod +x /app/docker-entrypoint.sh
USER appuser
EXPOSE 8000
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
