FROM python:3.11-slim

WORKDIR /app

# Install Tesseract OCR (offline $0 MaskVault PII BBox) + FFmpeg (BackgroundTasks cinema)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    tesseract-ocr \
    tesseract-ocr-eng \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m spacy download en_core_web_sm \
    && python -c "from flashrank import Ranker; Ranker(model_name='ms-marco-TinyBERT-L-2-v2'); print('FlashRank cache pre-warmed')"

COPY . .

# Google Cloud Run (asia-south1 Mumbai, port 8000)
ENV PORT=8000
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD curl -sf http://localhost:8000/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
