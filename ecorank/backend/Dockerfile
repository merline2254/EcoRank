FROM python:3.11-slim

WORKDIR /app/ecorank/backend

ENV MODELS_DIR=/models
ENV PROCESSED_DIR=/models/data/processed

RUN (apt-get update --fix-missing || apt-get update) && apt-get install -y --no-install-recommends \
    curl gcc g++ && rm -rf /var/lib/apt/lists/*

COPY ecorank/backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN python -c "import nltk; nltk.download('punkt'); nltk.download('punkt_tab'); nltk.download('stopwords'); nltk.download('wordnet')"

COPY ecorank/backend/ ./
COPY ecorank/models/ /seed/models/
COPY ecorank/data/processed/ /seed/data/processed/

EXPOSE 8000

CMD ["sh", "-c", "if [ ! -f /models/training_manifest.json ]; then cp -a /seed/models/. /models/; mkdir -p /models/data; cp -a /seed/data/processed/. /models/data/processed/; fi && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
