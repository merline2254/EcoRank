# EcoRank: A Hybrid Recommender Framework for Sustainable Product Ranking

> **MCA Research Project** — Multi-Objective Optimization | Content-Knowledge Recommendation | Amazon Reviews 2023

---

## Project Structure

```
ecorank/
├── backend/                   # FastAPI + Python ML Backend
│   ├── app/
│   │   ├── api/               # REST endpoints (products, recommendations, evaluation, sustainability, optimization)
│   │   ├── preprocessing/     # Data loading, cleaning, user-item matrix
│   │   ├── recommenders/      # Content-Knowledge hybrid + legacy baselines
│   │   ├── sustainability/    # EcoRank Proxy Scorer (8 indicators)
│   │   ├── optimization/      # Multi-objective EcoRank optimizer + Pareto
│   │   ├── evaluation/        # Precision@K, Recall@K, NDCG@K, HitRate@K
│   │   ├── services/          # Hybrid recommender + Model manager
│   │   └── models/            # Pydantic schemas
│   ├── train_models.py        # End-to-end training pipeline
│   ├── requirements.txt       # Python dependencies
│   └── Dockerfile
├── frontend/                  # SvelteKit + Tailwind CSS v4
│   ├── src/
│   │   ├── routes/            # Dashboard, Recommend, Products, EcoRank, Evaluation, Sustainability, Optimize, Methodology, Auth
│   │   ├── components/        # Sidebar, Chart, ProductCard, ScoreRing, ProgressBar, LoadingSpinner
│   │   ├── services/api.js    # API client
│   │   └── lib/authStore.js   # Auth + Firebase
│   └── Dockerfile
├── data/
│   ├── raw/generate_dataset.py   # Synthetic AmazonReviews2023 dataset generator
│   └── processed/                # Parquet files (generated on training)
├── models/                       # Trained model artifacts (generated on training)
├── docker-compose.yml
└── .env.example
```

---

## Quick Start

### 1. Backend Setup

```powershell
cd ecorank\backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

# Download a real Amazon Reviews 2023 sample if needed, then train and evaluate
python train_models.py

# Start API server
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### 2. Frontend Setup

```powershell
cd ecorank\frontend
npm install
npm run dev
```

Frontend: http://localhost:5173

### 3. Docker (Full Stack)

```bash
cp .env.example .env
# Edit .env with your Firebase credentials
docker compose up --build
```

---

## Active ML Pipeline

| Component | Algorithm | Description |
|-----------|-----------|-------------|
| Content retrieval | Field-weighted TF-IDF + Cosine Similarity | Separate title, category, and context indexes; unigram-to-trigram features with sublinear TF |
| Eco scoring | Weighted keyword ontology | Sustainability proxy from product text |
| Rating | Bayesian smoothing | Shrinks low-review product ratings toward catalog mean |
| EcoRank | Preference-weighted utility | Relevance, eco score, inverse price, and smoothed rating |
| Pareto | Dominance analysis | Relevance vs. eco-score frontier |
| Evaluation baseline | Popularity ranking | Compared to EcoRank using held-out positive reviews |

### EcoRank Formula

```
EcoRank(p) = w₁×Relevance + w₂×Sustainability + w₃×Rating + w₄×Value
Subject to: Σwᵢ = 1
```

Default weights: Relevance=65%, Sustainability=15%, Rating=10%, Value=10%.
Preference settings adjust the Relevance/Sustainability and Value weights. The
deployed recommender does not currently use collaborative filtering; that code
remains only as a legacy baseline.

Search uses an in-memory exact-token posting index. Multi-token queries require
every query term in the product title; single-token body matches are considered
only when title matches cannot fill the requested page. Relevance filtering
happens before EcoRank scoring and Pareto analysis. Results are ordered by
`final_score = 0.35 × relevance_score + 0.65 × eco_score`. The compact
`products` response contains no image fields. `carbon_rating` is `null` because
the catalog contains no measured carbon-footprint data; EcoRank scores are
sustainability proxies, not carbon measurements.

---

## Dataset

`python train_models.py` uses the authentic Amazon Reviews 2023 source
(`McAuley-Lab/Amazon-Reviews-2023`) by default. It ingests 4,000 products
and 10,000 reviews per category across Home & Kitchen, Beauty & Personal Care,
and Patio, Lawn & Garden (12,000 products total) when the local real-data cache
does not match the requested size. The script
trains and evaluates against matching product/review IDs, writes the active
catalog used by the API, and saves a `models/training_manifest.json` with the
actual dataset and split counts. Use `--refresh-data` to re-ingest, or adjust
the sample size with `--products-per-category` and `--reviews-per-category`.

The public dataset is streamed and cached locally under
`data\processed\amazon2023_real\`; training then copies the selected real sample
to `data\processed\` for the application. This does not overwrite the raw
synthetic demo files.

The synthetic generator at `data/raw/generate_dataset.py` is retained only for
explicit demo/testing runs:

```powershell
python train_models.py --dataset synthetic
```

The real source review fields include `user_id`, `parent_asin`, `rating`, `timestamp`,
`title`, `text`, and `category`. Product metadata includes `parent_asin`,
`title`, `features`, `description`, `price`, `categories`, `main_category`,
`average_rating`, and `rating_number`.

The Amazon Reviews 2023 dataset is described by Hou et al. (2024):

```bibtex
@article{hou2024bridging,
  title={Bridging Language and Items for Retrieval and Recommendation},
  author={Hou, Yupeng and Li, Jiacheng and He, Zhankui and Yan, An and Chen, Xiusi and McAuley, Julian},
  journal={arXiv preprint arXiv:2403.03952},
  year={2024}
}
```

> **Disclaimer**: Sustainability scores are keyword-derived EcoRank proxy values, not official environmental certifications or lifecycle-impact measurements. Offline ranking metrics use held-out ratings of 4 or 5, only the actually held-out item is relevant, and the query profile comes from training-history product titles with seen items excluded.

---

## Technology Stack

- **Frontend**: SvelteKit 5, Tailwind CSS v4, Chart.js, Firebase
- **Backend**: FastAPI, Python 3.11, Pandas, NumPy, Scikit-learn, SciPy
- **Storage**: Firebase Firestore (user profiles/preferences)
- **Auth**: Firebase Authentication
- **Infra**: Docker, Docker Compose

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/statistics` | Dataset statistics |
| GET | `/api/products` | List/search products |
| GET | `/api/products/{id}` | Product detail |
| POST | `/api/recommend` | Hybrid recommendations |
| POST | `/api/ecorank` | EcoRank-optimized recommendations |
| POST | `/api/sustainability` | Sustainability proxy score |
| GET | `/api/sustainability/analysis` | Aggregated sustainability analysis |
| POST | `/api/optimize` | Multi-objective optimization with custom weights |
| GET | `/api/evaluation` | Model evaluation metrics |
