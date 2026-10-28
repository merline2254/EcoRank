"""
Recommendation Endpoints – Cascaded Content-Knowledge Hybrid Architecture.

POST /api/recommend
  Primary entry point.  Accepts a free-text query + optional preference dict.
  Returns Top-K recommendations with Pareto badges.

POST /api/ecorank
  Alias for /api/recommend (backward-compatible path used by Svelte frontend).
"""
import logging
from fastapi import APIRouter, HTTPException
import numpy as np
from app.models.schemas import SearchRecommendRequest
from app.services.model_manager import model_manager

router = APIRouter()
logger = logging.getLogger(__name__)


def json_safe(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    return value


def to_product_contract(recommendations: list[dict]) -> list[dict]:
    """Expose the compact research-product contract without storefront fields."""
    fields = (
        "id",
        "title",
        "category",
        "material",
        "price",
        "eco_score",
        "carbon_rating",
        "relevance_score",
        "final_score",
    )
    return [{field: item.get(field) for field in fields} for item in recommendations]


def _run_recommendation(
    query: str,
    user_preferences: dict | None,
    weights: dict[str, float] | None,
    top_k: int,
    category: str | None,
):
    """Shared logic for both /recommend and /ecorank."""
    if not model_manager.is_ready:
        raise HTTPException(
            status_code=503,
            detail="Models not ready. Run train_models.py first."
        )

    if not query or not query.strip():
        raise HTTPException(status_code=400, detail="Query string cannot be empty.")

    try:
        recs = model_manager.ck_recommender.recommend(
            query=query.strip(),
            user_preferences=user_preferences,
            weights_override=weights,
            top_k=top_k,
            category=category,
        )

        # Derive the weights that were actually applied
        weights_used = model_manager.ck_recommender.derive_weights(
            user_preferences or {},
            weights,
        )

        # Identify Pareto optimal subset
        pareto_items = [r for r in recs if r.get("is_pareto")]

        safe_recs = json_safe(recs)
        safe_pareto_items = json_safe(pareto_items)
        safe_weights = json_safe(weights_used)

        return {
            "status": "success",
            "count": len(safe_recs),
            "products": json_safe(to_product_contract(safe_recs)),
            "query": query.strip(),
            "weights_used": safe_weights,
            "recommendations": safe_recs,
            "pareto_optimal_products": safe_pareto_items,
            "total": len(recs),
            "architecture": "Cascaded Content-Knowledge Hybrid",
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Recommendation request failed for query %r", query)
        raise HTTPException(
            status_code=500,
            detail=f"Recommendation error: {str(e)}"
        )


@router.post("/recommend")
async def recommend(request: SearchRecommendRequest):
    """
    Generate Cascaded Content-Knowledge Hybrid recommendations for a query.

    Stream 1 – In-memory exact-token retrieval with a strict multi-token title gate
    Stream 2 – Knowledge-based eco-score (tanh saturation curve)
    Fixed 35/65 relevance/eco ranking; legacy weighted scores and
    L1-normalised weights remain available for compatibility.
    2D Pareto dominance post-filter over (rel_score, eco_score).
    """
    return _run_recommendation(
        query=request.query,
        user_preferences=request.user_preferences,
        weights=request.weights,
        top_k=request.top_k,
        category=request.category,
    )


@router.post("/ecorank")
async def ecorank(request: SearchRecommendRequest):
    """
    Alias route kept for Svelte frontend backward compatibility.
    Delegates to the same Cascaded Content-Knowledge pipeline as /recommend.
    """
    return _run_recommendation(
        query=request.query,
        user_preferences=request.user_preferences,
        weights=request.weights,
        top_k=request.top_k,
        category=request.category,
    )
