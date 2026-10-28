"""Products endpoints."""
import math
import json
import logging
from typing import List, Optional
import pandas as pd
import numpy as np
from fastapi import APIRouter, HTTPException, Query
from app.services.model_manager import model_manager
from app.recommender import get_canonical_title

logger = logging.getLogger(__name__)
router = APIRouter()


def safe_float(val, default: float = 0.0) -> float:
    try:
        if val is None or pd.isna(val):
            return default
        f = float(val)
        return default if math.isnan(f) or math.isinf(f) else f
    except Exception:
        return default


def safe_int(val, default: int = 0) -> int:
    try:
        if val is None or pd.isna(val):
            return default
        return int(val)
    except Exception:
        return default


def safe_list(val) -> list:
    if isinstance(val, np.ndarray):
        return [str(x) for x in val.tolist() if x is not None and not pd.isna(x)]
    if isinstance(val, list):
        return [str(x) for x in val if x is not None and not pd.isna(x)]
    if val is None:
        return []
    if isinstance(val, str):
        return [val] if val.strip() else []
    try:
        if pd.isna(val):
            return []
    except (TypeError, ValueError):
        return []
    return []


@router.get("/products")
async def list_products(
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0)
):
    if not model_manager.is_ready:
        raise HTTPException(status_code=503, detail="Models not ready")
    
    try:
        df = model_manager.metadata_df.copy()
        
        if category and category.strip():
            df = df[df['main_category'] == category.strip()]
        
        if search and search.strip():
            import re
            search_terms = [t.strip().lower() for t in search.split() if t.strip()]
            if search_terms:
                titles = df['title'].fillna('').astype(str).str.lower()
                categories = df['main_category'].fillna('').astype(str).str.lower()
                descriptions = df['description'].apply(lambda d: ' '.join(safe_list(d))).str.lower()
                features = df['features'].apply(lambda f: ' '.join(safe_list(f))).str.lower()

                scores = pd.Series(0.0, index=df.index)
                for term in search_terms:
                    pattern = r'\b' + re.escape(term) + r'\b'
                    title_exact = titles.str.contains(pattern, regex=True, na=False).astype(float) * 100.0
                    title_sub = titles.str.contains(term, regex=False, na=False).astype(float) * 30.0
                    cat_exact = categories.str.contains(pattern, regex=True, na=False).astype(float) * 10.0
                    feat_exact = features.str.contains(pattern, regex=True, na=False).astype(float) * 5.0
                    desc_exact = descriptions.str.contains(pattern, regex=True, na=False).astype(float) * 1.0

                    scores += title_exact + title_sub + cat_exact + feat_exact + desc_exact

                matching_mask = scores > 0
                df = df[matching_mask].copy()
                df['_search_score'] = scores[matching_mask]

                if len(search_terms) > 1 and not df.empty:
                    title_all_match = pd.Series(True, index=df.index)
                    for term in search_terms:
                        pattern = r'\b' + re.escape(term) + r'\b'
                        match_term = (
                            df['title'].fillna('').astype(str).str.lower().str.contains(pattern, regex=True, na=False) |
                            df['title'].fillna('').astype(str).str.lower().str.contains(term, regex=False, na=False)
                        )
                        title_all_match = title_all_match & match_term
                    df.loc[title_all_match, '_search_score'] += 500.0

                if not df.empty and '_search_score' in df.columns:
                    df = df.sort_values(by=['_search_score', 'sustainability_score'], ascending=[False, False])

        if not df.empty:
            df['_canonical_title'] = df['title'].fillna('').astype(str).apply(get_canonical_title)
            df = df.drop_duplicates(subset=['parent_asin'])
            df = df.drop_duplicates(subset=['_canonical_title'])

        total = len(df)
        df_page = df.iloc[offset:offset + limit]
        
        products = []
        for _, row in df_page.iterrows():
            products.append({
                "product_id": str(row.get('parent_asin', '')),
                "title": str(row.get('title', '') or ''),
                "main_category": str(row.get('main_category', '') or ''),
                "price": safe_float(row.get('price'), 0.0),
                "average_rating": safe_float(row.get('average_rating'), 0.0),
                "rating_number": safe_int(row.get('rating_number'), 0),
                "sustainability_score": safe_float(row.get('sustainability_score'), 0.0),
                "features": safe_list(row.get('features')),
            })
        
        return {"products": products, "total": total, "offset": offset, "limit": limit}
    except Exception as e:
        logger.error(f"Error in list_products: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal Error in product catalog: {str(e)}")


@router.get("/products/{product_id}")
async def get_product(product_id: str):
    if not model_manager.is_ready:
        raise HTTPException(status_code=503, detail="Models not ready")
    
    try:
        df = model_manager.metadata_df
        row = df[df['parent_asin'] == product_id]
        
        if row.empty:
            raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
        
        row = row.iloc[0]
        
        # Sustainability details
        sus_detail = model_manager.sus_scorer.get_score(product_id) or {}
        
        return {
            "product_id": str(row.get('parent_asin', '')),
            "title": str(row.get('title', '') or ''),
            "main_category": str(row.get('main_category', '') or ''),
            "price": safe_float(row.get('price'), 0.0),
            "average_rating": safe_float(row.get('average_rating'), 0.0),
            "rating_number": safe_int(row.get('rating_number'), 0),
            "features": safe_list(row.get('features')),
            "description": safe_list(row.get('description')),
            "sustainability_score": safe_float(row.get('sustainability_score'), 0.0),
            "sustainability_breakdown": sus_detail.get('breakdown', {}),
            "content_text": str(row.get('content_text', ''))[:500],
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in get_product({product_id}): {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal Error in product catalog detail: {str(e)}")


@router.get("/categories")
async def list_categories():
    if not model_manager.is_ready:
        raise HTTPException(status_code=503, detail="Models not ready")
    cats = [c for c in list(model_manager.metadata_df['main_category'].dropna().unique()) if c]
    return {"categories": sorted(cats)}

