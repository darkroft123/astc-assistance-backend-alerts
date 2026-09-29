FROM python:3.11-slim

# Install system dependencies needed for OpenCV, ONNX Runtime, and InsightFace
RUN apt-get update && apt-get install -y \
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

# Install Python dependencies (includes python-multipart, insightface, onnxruntime)
# Indice por defecto pypi.org (lento pero confiable); si querés espejo rapido cuando tu red lo soporte:
#   --build-arg PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple
ARG PIP_INDEX_URL=https://pypi.org/simple
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --default-timeout=300 --retries 10 -i "${PIP_INDEX_URL}" -r requirements.txt

COPY . .

# Ensure writable runtime dirs for arbitrary UID (K8s runAsUser 2000), avoiding Permission denied on photo temp files
RUN mkdir -p /app/imagenes_recibidas /app/resultados && chmod -R 0777 /app/imagenes_recibidas /app/resultados

EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
