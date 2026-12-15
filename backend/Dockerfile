FROM python:3.11-slim

WORKDIR /app

# Install FFmpeg (BackgroundTasks storybook cinema) + Tesseract OCR (offline $0 MaskVault PII BBox)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    tesseract-ocr \
    tesseract-ocr-eng \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m spacy download en_core_web_sm

COPY . .

# Default port 7860 for Hugging Face Spaces; override with -e PORT=8000 for Cloud Run / local dev
ENV PORT=7860
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

EXPOSE 7860 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD sh -c 'curl -sf http://localhost:${PORT:-7860}/health || exit 1'

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-7860}"]
