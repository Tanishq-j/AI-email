FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Bake FastEmbed ONNX model at build time only for worker (Step 5 C8 / Part B2)
ARG BAKE_EMBEDDER=false
ENV FASTEMBED_CACHE_PATH=/app/.fastembed_cache
RUN if [ "$BAKE_EMBEDDER" = "true" ]; then python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"; fi

# Copy application source
COPY . .

ENV PYTHONPATH=/app

CMD ["celery", "-A", "app.queue.celery_app", "worker", "-Q", "critical,actions,pipeline,ingest,maintenance"]
