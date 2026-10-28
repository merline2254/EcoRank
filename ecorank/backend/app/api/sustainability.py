"""Sustainability analysis endpoints."""
from fastapi import APIRouter, HTTPException
from app.models.schemas import SustainabilityRequest
from app.services.model_manager import model_manager

router = APIRouter()


@router.post("/sustainability")
async def get_sustainability(request: SustainabilityRequest):
    """Get sustainability proxy score for a product."""
    if not model_manager.is_ready:
        raise HTTPException(status_code=503, detail="Models not ready.")
    
    score_detail = model_manager.sus_scorer.get_score(request.product_id)
    
    if not score_detail:
        raise HTTPException(status_code=404, detail=f"Product {request.product_id} not found in scorer.")
    
    return {
        "product_id": request.product_id,
        "total_sustainability_proxy_score": score_detail.get('total_score', 0.0),
        "disclaimer": "This is an EcoRank Sustainability Proxy Score derived from keyword analysis of product text. It is NOT an official environmental certification.",
        "breakdown": score_detail.get('breakdown', {}),
        "indicators": list(score_detail.get('breakdown', {}).keys())
    }


@router.get("/sustainability/analysis")
async def sustainability_analysis():
    """Get sustainability analysis across all products."""
    if not model_manager.is_ready:
        raise HTTPException(status_code=503, detail="Models not ready.")
    
    df = model_manager.metadata_df
    sus_scorer = model_manager.sus_scorer
    
    # Distribution stats
    distribution = sus_scorer.get_distribution()
    
    # Top sustainable products
    top_sustainable = sus_scorer.get_top_sustainable(n=10)
    top_details = []
    for item in top_sustainable:
        product_row = df[df['parent_asin'] == item['product_id']]
        if not product_row.empty:
            row = product_row.iloc[0]
            top_details.append({
                "product_id": item['product_id'],
                "title": row.get('title', ''),
                "main_category": row.get('main_category', ''),
                "sustainability_score": item['score'],
                "average_rating": float(row.get('average_rating', 0.0))
            })
    
    # Category-wise sustainability
    cat_sustainability = {}
    if 'sustainability_score' in df.columns and 'main_category' in df.columns:
        for cat, group in df.groupby('main_category'):
            cat_sustainability[cat] = round(float(group['sustainability_score'].mean()), 4)

    # Indicator importance
    indicator_info = {
        name: {
            "weight": cfg["weight"],
            "description": cfg["description"]
        }
        for name, cfg in sus_scorer.indicators.items()
    }
    
    return {
        "disclaimer": "All sustainability scores are EcoRank Proxy Scores derived from product text analysis, not official certifications.",
        "distribution": distribution,
        "top_sustainable_products": top_details,
        "category_sustainability": cat_sustainability,
        "indicator_definitions": indicator_info,
        "factors_used": list(sus_scorer.indicators.keys())
    }
