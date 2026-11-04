FROM python:3.11-slim

# Install system dependencies needed for OpenCV, ONNX Runtime, and InsightFace
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    libxdamage1 \
    libxfixes3 \
    libxcb-shm0 \
    libxcb-render0 \
    libxcb1 \
    libx11-6 \
    libxext6 \
    libxrender1 \
    libxtst6 \
    libxi6 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Safe runtime environment for non-root UID (e.g. K8s runAsUser: 2000)
ENV HOME=/tmp
ENV INSIGHTFACE_ROOT=/app/.insightface

ARG PIP_INDEX_URL=https://pypi.org/simple
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --default-timeout=300 --retries 10 -i "${PIP_INDEX_URL}" -r requirements.txt

COPY . .

# Pre-download InsightFace buffalo_sc model at build time and grant full permissions to runtime directories
RUN mkdir -p /app/.insightface /app/imagenes_recibidas /app/resultados \
    && python -c "from uniface import get_shared_app; get_shared_app(); print('InsightFace buffalo_sc preloaded successfully')" \
    && chmod -R 0777 /app/.insightface /app/imagenes_recibidas /app/resultados

RUN useradd -u 2000 -m appuser
USER appuser
EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
