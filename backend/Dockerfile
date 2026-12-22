FROM python:3.11-slim

WORKDIR /app

# System deps for onnxruntime + rapidocr
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# CPU build of torch: the default one brings gigabytes of GPU libraries.
COPY requirements.txt .
RUN pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# Both search models, so a cold start doesn't download them.
ENV HF_HOME=/app/.hf
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; SentenceTransformer('all-MiniLM-L6-v2'); CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"

COPY . .

# Joker art, search index and fallback detector. None of it is in the repo, so a host without a
# disk needs it in the image. The key is a placeholder: nothing here calls a model.
RUN MODEL_ACCESS_KEY=build sh -c "python scripts/build_joker_art.py \
    && python scripts/build_index.py \
    && python scripts/download_models.py"

ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ANONYMIZED_TELEMETRY=False
ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT"]
