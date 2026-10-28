"""
EcoRank FastAPI Application
Main entry point for the recommendation API.
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import products, recommendations, evaluation, sustainability, optimization, stats
from app.services.model_manager import model_manager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(name)s %(levelname)s %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load models on startup."""
    logger.info("Starting EcoRank API...")
    model_manager.load_all()
    if model_manager.is_ready:
        logger.info("Models loaded. API ready.")
    else:
        logger.warning("Models not loaded. Run 'python train_models.py' first.")
    yield
    logger.info("Shutting down EcoRank API...")


app = FastAPI(
    title="EcoRank API",
    description="""
## EcoRank: Phrase-Gated Content-Knowledge Recommendation Engine

This API provides endpoints for:
- **Query-Based Recommendations** (Cascaded Content-Knowledge Hybrid)
- **EcoRank Scoring** (Multi-Attribute Utility with L1-Norm weights)
- **Sustainability Proxy Scoring** (8-factor Knowledge-Based Taxonomy)
- **Model Evaluation** (Precision@K, Recall@K, NDCG@K etc.)

### Architecture
Two-stream cascaded pipeline operating on AmazonReviews2023 dataset schema:
- **Stream 1** – In-memory exact-token retrieval with strict multi-token title gating (S_rel)
- **Final ranking** – 35% relevance + 65% sustainability proxy
- **Stream 2** – Knowledge-Based Eco-Scorer: EcoScore = tanh(0.35·k)
- **Bayesian Rating Smoothing**: WR = (v/(v+m))·R + (m/(v+m))·C
- **L1-Norm Weight Derivation**: w_i = v_i / Σ v_j
- **2D Pareto Dominance Post-Filter** over (rel_score, eco_score)

### Metadata fields
`parent_asin`, `title`, `features`, `description`, `price`, `categories`, `main_category`, `average_rating`, `rating_number`

### Sustainability Disclaimer
Eco scores are **EcoRank Proxy Scores** derived from keyword analysis of product text.
They are NOT official environmental certifications.
    """,
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS
raw_origins = os.getenv("ALLOWED_ORIGINS", "*")
if raw_origins.strip() == "*":
    origins = ["*"]
else:
    origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(stats.router, prefix="/api", tags=["Statistics"])
app.include_router(products.router, prefix="/api", tags=["Products"])
app.include_router(recommendations.router, prefix="/api", tags=["Recommendations"])
app.include_router(sustainability.router, prefix="/api", tags=["Sustainability"])
app.include_router(optimization.router, prefix="/api", tags=["Optimization"])
app.include_router(evaluation.router, prefix="/api", tags=["Evaluation"])


@app.get("/api/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy" if model_manager.is_ready else "degraded",
        "models_loaded": model_manager.is_ready,
        "message": "EcoRank API running" + (" - models ready" if model_manager.is_ready else " - run train_models.py first")
    }


@app.get("/api/model-status", tags=["Health"])
async def model_status():
    return {
        "cascaded_ck_recommender": (
            model_manager.ck_recommender is not None
            and model_manager.ck_recommender.is_trained()
        ),
        "sustainability_scorer": (
            model_manager.sus_scorer is not None
            and model_manager.sus_scorer.is_fitted()
        ),
        "all_ready": model_manager.is_ready,
        "architecture": "Cascaded Content-Knowledge Hybrid (CF removed)",
    }
