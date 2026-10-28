"""
Hybrid Recommendation Service
Combines content-based and collaborative filtering using:
Hybrid Score = alpha * Content Score + (1 - alpha) * Collaborative Score
"""
import logging
import numpy as np
import pandas as pd
from typing import List, Dict, Optional

from app.recommender import get_canonical_title

logger = logging.getLogger(__name__)


class HybridRecommender:
    """Hybrid recommender combining CB + CF."""

    def __init__(self, cb_model, cf_model, sus_scorer, optimizer, metadata_df):
        self.cb_model = cb_model
        self.cf_model = cf_model
        self.sus_scorer = sus_scorer
        self.optimizer = optimizer
        self.metadata_df = metadata_df
        self._product_lookup = {
            row['parent_asin']: row.to_dict()
            for _, row in metadata_df.iterrows()
        }

    def _get_metadata(self, product_id: str) -> dict:
        return self._product_lookup.get(product_id, {})

    def get_recommendations(
        self,
        query_product_id: str,
        user_id: Optional[str] = None,
        top_k: int = 10,
        alpha: float = 0.5,
        category_filter: Optional[str] = None,
        preference_keywords: Optional[List[str]] = None
    ) -> List[Dict]:
        """
        Generate hybrid recommendations.
        alpha: weight for content-based (1-alpha for collaborative)
        """
        # Retrieve a large candidate pool for multi-objective re-ranking
        candidate_pool_size = max(top_k * 10, 100)
        cb_recs = self.cb_model.get_similar_products(query_product_id, top_k=candidate_pool_size)
        
        if user_id:
            cf_recs = self.cf_model.get_recommendations_for_user(user_id, top_k=candidate_pool_size)
        else:
            cf_recs = self.cf_model.get_recommendations_for_item(query_product_id, top_k=candidate_pool_size)

        query_meta = self._get_metadata(query_product_id) or {}
        query_cat = query_meta.get('main_category', '')

        # Build unified score dict
        cb_dict = {r['product_id']: r['content_score'] for r in cb_recs}
        cf_dict = {r['product_id']: r['collaborative_score'] for r in cf_recs}

        # Max raw content score for scaling
        max_cb = max(cb_dict.values()) if cb_dict and max(cb_dict.values()) > 0 else 1.0

        all_candidates = set(cb_dict.keys()) | set(cf_dict.keys())
        # Exclude query product
        all_candidates.discard(query_product_id)

        candidates = []
        for pid in all_candidates:
            meta = self._get_metadata(pid)
            if not meta:
                continue

            cand_cat = meta.get('main_category', '')

            # Apply explicit category filter if specified
            if category_filter and cand_cat != category_filter:
                continue

            raw_cb = cb_dict.get(pid, 0.0)
            
            # Scale raw content score to [0, 1] relative to top match
            scaled_cb = min(raw_cb / max_cb, 1.0) if max_cb > 0 else raw_cb
            
            # Apply category affinity weighting (boost same category items)
            if query_cat and cand_cat == query_cat:
                cb_score = min(scaled_cb * 1.25, 1.0)
            else:
                cb_score = scaled_cb * 0.60

            cf_score = cf_dict.get(pid, 0.0)
            cf_score_normalized = min(cf_score, 1.0) if cf_score > 0 else 0.0

            # Compute preference score from keywords
            pref_score = 0.5
            if preference_keywords:
                content = str(meta.get('content_text_clean', '')) + " " + str(meta.get('title', ''))
                kw_matches = sum(1 for kw in preference_keywords if kw.lower() in content.lower())
                pref_score = min(kw_matches / max(len(preference_keywords), 1), 1.0)
                pref_score = 0.3 + 0.7 * pref_score  # floor at 0.3

            # Sustainability score
            sus_score = float(meta.get('sustainability_score', 0.0))
            if sus_score == 0.0:
                sus_detail = self.sus_scorer.get_score(pid)
                sus_score = sus_detail.get('total_score', 0.0)

            hybrid_score = round(alpha * cb_score + (1 - alpha) * cf_score_normalized, 4)

            candidates.append({
                "product_id": pid,
                "title": meta.get('title', 'Unknown'),
                "main_category": cand_cat,
                "price": float(meta.get('price', 0.0)),
                "average_rating": float(meta.get('average_rating', 3.0)),
                "rating_number": int(meta.get('rating_number', 0)),
                "content_score": round(cb_score, 4),
                "collaborative_score": round(cf_score_normalized, 4),
                "sustainability_score": round(sus_score, 4),
                "preference_score": round(pref_score, 4),
                "alpha": alpha,
                "hybrid_score": hybrid_score,
                "relevance_score": hybrid_score
            })

        if not candidates:
            logger.warning(f"No candidates for {query_product_id}. Using popularity fallback.")
            return self._popularity_fallback(top_k)

        # Apply EcoRank multi-objective optimization
        ranked = self.optimizer.compute_ecorank_scores(candidates)

        # Add Pareto analysis
        ranked = self.optimizer.pareto_analysis(ranked)

        # Add explanation
        for item in ranked:
            item['explanation'] = self.optimizer.generate_explanation(item)
            item['sustainability_breakdown'] = self.sus_scorer.get_score(item['product_id']).get('breakdown', {})

        # Deduplicate recommendations by canonical base title so variants don't repeat
        seen_canonical_titles = set()
        deduped_ranked = []
        for item in ranked:
            canonical_key = get_canonical_title(item.get('title', ''))

            if canonical_key in seen_canonical_titles:
                continue
            seen_canonical_titles.add(canonical_key)
            deduped_ranked.append(item)

        return deduped_ranked[:top_k]

    def _popularity_fallback(self, top_k: int) -> List[Dict]:
        top = self.metadata_df.nlargest(top_k, 'average_rating')
        results = []
        for _, row in top.iterrows():
            sus_score = float(row.get('sustainability_score', 0.0))
            results.append({
                "product_id": row['parent_asin'],
                "title": row.get('title', ''),
                "main_category": row.get('main_category', ''),
                "price": float(row.get('price', 0.0)),
                "average_rating": float(row.get('average_rating', 3.0)),
                "rating_number": int(row.get('rating_number', 0)),
                "content_score": 0.0,
                "collaborative_score": 0.0,
                "sustainability_score": sus_score,
                "preference_score": 0.5,
                "hybrid_score": 0.0,
                "relevance_score": 0.0,
                "ecorank_score": sus_score,
                "ecorank_rank": len(results) + 1,
                "explanation": "Top-rated product (popularity fallback)",
                "is_pareto_optimal": False,
                "sustainability_breakdown": {}
            })
        return results
