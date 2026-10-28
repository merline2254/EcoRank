"""Statistics endpoint."""
from fastapi import APIRouter, HTTPException
from app.services.model_manager import model_manager

router = APIRouter()


@router.get("/statistics")
async def get_statistics():
    if not model_manager.is_ready:
        raise HTTPException(status_code=503, detail="Models not loaded. Run train_models.py first.")
    
    stats = dict(model_manager.stats)
    
    # Rating distribution
    reviews_df = model_manager.reviews_df
    if reviews_df is not None:
        rating_dist = reviews_df['rating'].value_counts().sort_index()
        stats['rating_distribution'] = {str(int(k)): int(v) for k, v in rating_dist.items()}
    
    # Category distribution
    metadata_df = model_manager.metadata_df
    if metadata_df is not None:
        cat_dist = metadata_df['main_category'].value_counts()
        stats['category_distribution'] = {k: int(v) for k, v in cat_dist.items()}

        # Sustainability distribution
        if 'sustainability_score' in metadata_df.columns:
            sus_stats = model_manager.sus_scorer.get_distribution()
            stats['sustainability_distribution'] = sus_stats

    return stats
