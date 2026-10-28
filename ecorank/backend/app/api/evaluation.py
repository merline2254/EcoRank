"""Evaluation results endpoint."""
from fastapi import APIRouter, HTTPException
from app.services.model_manager import model_manager

router = APIRouter()

@router.get("/evaluation")
async def get_evaluation():
    """Return metrics and dataset counts from the active training run."""
    k = 5
    by_k = model_manager.evaluation_results.get(str(k), {})
    if not by_k:
        raise HTTPException(
            status_code=503,
            detail="No training evaluation is available. Run train_models.py first.",
        )

    baseline = by_k.get("Popularity Baseline", {})
    ecorank = by_k.get("Content-Knowledge Hybrid (EcoRank)", {})
    if not baseline or not ecorank:
        raise HTTPException(
            status_code=503,
            detail="Training results do not contain the required K=5 comparisons.",
        )

    manifest = model_manager.training_manifest
    reviews = model_manager.reviews_df
    catalog_products_with_reviews = 0
    if reviews is not None and model_manager.metadata_df is not None:
        catalog_products_with_reviews = int(
            reviews.loc[
                reviews["parent_asin"].isin(model_manager.metadata_df["parent_asin"]),
                "parent_asin",
            ].nunique()
        )

    def architecture(name, tag, metrics):
        return {
            "name": name,
            "tag": tag,
            "precision": metrics.get(f"Precision@{k}", 0.0),
            "recall": metrics.get(f"Recall@{k}", 0.0),
            "f1": metrics.get(f"F1@{k}", 0.0),
            "ndcg": metrics.get(f"NDCG@{k}", 0.0),
            "hitRate": metrics.get(f"HitRate@{k}", 0.0),
            "avgSustainability": metrics.get(f"AvgSustainability@{k}", 0.0),
            "ecoGainPercent": metrics.get(f"AvgEcoGain@{k}", 0.0),
            "latencyMs": 0.0,
        }

    return {
        "metadata": {
            "k": k,
            "usersEvaluated": manifest.get("positive_users_evaluated", 0),
            "trainingReviews": manifest.get("training_reviews", 0),
            "catalogProducts": len(model_manager.metadata_df)
            if model_manager.metadata_df is not None else 0,
            "catalogProductsWithReviews": catalog_products_with_reviews,
            "splitStrategy": manifest.get(
                "split_strategy", "Per-user chronological leave-last-out"
            ),
            "datasetDescription": manifest.get(
                "dataset_source", "Training dataset source unavailable"
            ),
            "latencyNote": "Latency was not measured in this training run.",
            "sustainabilityDisclaimer": manifest.get(
                "sustainability_note",
                "Sustainability scores are keyword-derived proxy values.",
            ),
            "scopeNote": (
                "Metrics apply only to the recorded dataset sample and evaluation "
                "protocol; they are not evidence of generalization to all users."
            ),
        },
        "architectures": [
            architecture("Popularity Baseline", "BASELINE", baseline),
            architecture("EcoRank (Proposed)", "PROPOSED SYSTEM", ecorank),
        ],
    }
