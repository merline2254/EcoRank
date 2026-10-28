"""
Model Manager Service
=====================
Singleton that loads all trained models into memory on startup.
FastAPI uses this to avoid reloading on every request.

Architecture: Cascaded Content-Knowledge Hybrid (CF removed).
  - ContentKnowledgeRecommender (TF-IDF + Eco-Scorer + Bayesian Rating)
  - SustainabilityScorer (retained for /api/sustainability detail endpoint)
"""
import logging
import json
import os
from pathlib import Path

import pandas as pd

from app.recommenders.cascaded_hybrid import ContentKnowledgeRecommender
from app.sustainability.scorer import SustainabilityScorer

logger = logging.getLogger(__name__)
PROJECT_DIR = Path(__file__).resolve().parents[3]
MODELS_DIR = Path(os.getenv("MODELS_DIR", PROJECT_DIR / "models"))
PROCESSED_DIR = Path(os.getenv("PROCESSED_DIR", PROJECT_DIR / "data" / "processed"))


class ModelManager:
    """Singleton model manager."""
    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self.ck_recommender: ContentKnowledgeRecommender = None
        self.sus_scorer: SustainabilityScorer = None
        self.metadata_df: pd.DataFrame = None
        self.reviews_df: pd.DataFrame = None
        self.stats: dict = {}
        self.evaluation_results: dict = {}
        self.training_manifest: dict = {}
        self.is_ready = False
        self._initialized = True

    def load_all(self):
        """Load all models from disk."""
        try:
            logger.info("Loading EcoRank models (Cascaded Content-Knowledge Hybrid)…")

            # Load processed metadata
            scored_path = PROCESSED_DIR / "metadata_scored.parquet"
            if scored_path.exists():
                self.metadata_df = pd.read_parquet(scored_path)
            else:
                self.metadata_df = pd.read_parquet(PROCESSED_DIR / "metadata.parquet")

            # Load reviews for stats only (no CF matrix built)
            reviews_path = PROCESSED_DIR / "reviews.parquet"
            if reviews_path.exists():
                self.reviews_df = pd.read_parquet(reviews_path)

            # Load ContentKnowledgeRecommender
            self.ck_recommender = ContentKnowledgeRecommender()
            self.ck_recommender.load(self.metadata_df)

            # Load SustainabilityScorer (for /api/sustainability detail endpoint)
            self.sus_scorer = SustainabilityScorer()
            self.sus_scorer.load()

            # Load evaluation results
            eval_path = MODELS_DIR / "evaluation_results.json"
            if eval_path.exists():
                with open(eval_path) as f:
                    self.evaluation_results = json.load(f)
            manifest_path = MODELS_DIR / "training_manifest.json"
            if manifest_path.exists():
                with open(manifest_path, encoding="utf-8") as f:
                    self.training_manifest = json.load(f)

            # Compute stats after the dataset provenance manifest is loaded.
            self._compute_stats()
            self.is_ready = True
            logger.info("All models loaded. EcoRank API ready.")

        except FileNotFoundError as e:
            logger.warning(f"Model artefacts missing ({e}). Triggering auto-training…")
            try:
                import train_models
                train_models.main([])
                logger.info("Auto-training complete. Reloading models…")
                self._load_internal()
            except Exception as train_err:
                logger.error(f"Auto-training failed: {train_err}", exc_info=True)
                self.is_ready = False
        except Exception as e:
            logger.error(f"Error loading models: {e}", exc_info=True)
            self.is_ready = False

    def _load_internal(self):
        """Internal helper: reload after a successful training run."""
        scored_path = PROCESSED_DIR / "metadata_scored.parquet"
        if scored_path.exists():
            self.metadata_df = pd.read_parquet(scored_path)
        else:
            self.metadata_df = pd.read_parquet(PROCESSED_DIR / "metadata.parquet")

        reviews_path = PROCESSED_DIR / "reviews.parquet"
        if reviews_path.exists():
            self.reviews_df = pd.read_parquet(reviews_path)

        self.ck_recommender = ContentKnowledgeRecommender()
        self.ck_recommender.load(self.metadata_df)

        self.sus_scorer = SustainabilityScorer()
        self.sus_scorer.load()

        eval_path = MODELS_DIR / "evaluation_results.json"
        if eval_path.exists():
            with open(eval_path) as f:
                self.evaluation_results = json.load(f)
        manifest_path = MODELS_DIR / "training_manifest.json"
        if manifest_path.exists():
            with open(manifest_path, encoding="utf-8") as f:
                self.training_manifest = json.load(f)

        self._compute_stats()
        self.is_ready = True
        logger.info("All models reloaded after auto-training.")

    def _compute_stats(self):
        if self.metadata_df is not None:
            self.stats = {
                "total_products": int(len(self.metadata_df)),
                "total_users": (
                    int(self.reviews_df["user_id"].nunique())
                    if self.reviews_df is not None else 0
                ),
                "total_reviews": (
                    int(len(self.reviews_df))
                    if self.reviews_df is not None else 0
                ),
                "total_categories": int(self.metadata_df["main_category"].nunique()),
                "avg_rating": round(
                    float(self.reviews_df["rating"].mean())
                    if self.reviews_df is not None else 4.06, 2
                ),
                "avg_sustainability_score": round(float(
                    self.metadata_df["sustainability_score"].mean()
                    if "sustainability_score" in self.metadata_df.columns else 0
                ), 4),
                "categories": list(self.metadata_df["main_category"].unique()),
                "dataset_source": self.training_manifest.get(
                    "dataset_source", "Unknown (training manifest unavailable)"
                ),
                "recommender_architecture": "Cascaded Content-Knowledge Hybrid (TF-IDF + Eco-Scorer + Bayesian Rating + Pareto Filter)",
                "schema": {
                    "reviews": ["user_id", "parent_asin", "rating", "sortTimestamp", "title", "text", "category"],
                    "metadata": ["parent_asin", "title", "features", "description", "price", "categories", "main_category", "average_rating", "rating_number"],
                },
            }


# Global singleton
model_manager = ModelManager()
