FROM python:3.11-slim

WORKDIR /app

ENV MODELS_DIR=/models
ENV PROCESSED_DIR=/models/data/processed

# Install system dependencies
RUN (apt-get update --fix-missing || apt-get update) && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download NLTK data
RUN python -c "import nltk; nltk.download('punkt'); nltk.download('punkt_tab'); nltk.download('stopwords'); nltk.download('wordnet')"

# Copy application code
COPY . .

# Expose port
EXPOSE 8000

# Run training if models not present, then start API
CMD ["sh", "-c", "if [ ! -f /models/training_manifest.json ]; then python train_models.py; fi && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
