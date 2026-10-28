"""Optimization endpoint using the shared relevance-first retrieval pipeline."""
from fastapi import APIRouter, HTTPException

from app.models.schemas import OptimizeRequest
from app.services.model_manager import model_manager
from app.api.recommendations import to_product_contract

router = APIRouter()


@router.post("/optimize")
async def optimize(request: OptimizeRequest):
    """Run recommendations with explicit, normalized multi-objective weights."""
    if not model_manager.is_ready:
        raise HTTPException(status_code=503, detail="Models not ready.")
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    raw_weights = {
        "w_rel": request.w_rel,
        "w_eco": request.w_eco,
        "w_val": request.w_val,
        "w_rat": request.w_rat,
    }

    try:
        recommendations = model_manager.ck_recommender.recommend(
            query=request.query.strip(),
            user_preferences=request.user_preferences,
            weights_override=raw_weights,
            top_k=request.top_k,
            category=request.category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    normalized_weights = model_manager.ck_recommender.derive_weights(
        request.user_preferences or {},
        raw_weights,
    )
    pareto_items = (
        [item for item in recommendations if item.get("is_pareto")]
        if request.include_pareto
        else []
    )

    return {
        "status": "success",
        "count": len(recommendations),
        "products": to_product_contract(recommendations),
        "query": request.query.strip(),
        "weights_requested": raw_weights,
        "weights_normalised": normalized_weights,
        "formula": "final_score = (0.35 * relevance_score) + (0.65 * eco_score)",
        "ranking_note": (
            "The normalized request weights remain available for the legacy "
            "ecorank_score diagnostic; final_score controls result ordering."
        ),
        "recommendations": recommendations,
        "pareto_optimal_products": pareto_items,
        "total": len(recommendations),
    }
