"""
Sustainability Proxy Scoring Module
Derives EcoRank Sustainability Proxy Scores from real product content using NLP rule-based evaluation.
Evaluates text against 8 environmental indicators:
1. Organic
2. Recycled
3. Biodegradable
4. Energy-Efficient
5. Natural Materials
6. Chemical-Free
7. Plastic-Free
8. Fair-Trade

DISCLAIMER: These are derived proxy scores, NOT official environmental certifications.
"""
import logging
import os
import re
import numpy as np
import pandas as pd
import joblib
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger(__name__)
PROJECT_DIR = Path(__file__).resolve().parents[3]
MODELS_DIR = Path(os.getenv("MODELS_DIR", PROJECT_DIR / "models"))


ENVIRONMENTAL_INDICATORS = {
    "organic": {
        "label": "Organic",
        "keywords": ["organic", "usda organic", "gots certified", "pesticide-free", "bio-based"],
        "weight": 0.125,
        "description": "Organic cultivation without synthetic pesticides"
    },
    "recycled": {
        "label": "Recycled",
        "keywords": ["recycled", "post-consumer", "upcycled", "repurposed", "circular"],
        "weight": 0.125,
        "description": "Recycled post-consumer content and circular manufacturing"
    },
    "biodegradable": {
        "label": "Biodegradable",
        "keywords": ["biodegradable", "compostable", "decomposable", "plant-based", "zero-waste"],
        "weight": 0.125,
        "description": "Natural biodegradability and industrial/home compostability"
    },
    "energy_efficient": {
        "label": "Energy-Efficient",
        "keywords": ["energy-efficient", "energy star", "low power", "solar", "renewable", "rechargeable", "energy saving", "led"],
        "weight": 0.125,
        "description": "Low energy consumption and renewable energy operation"
    },
    "natural_materials": {
        "label": "Natural Materials",
        "keywords": ["bamboo", "stainless steel", "glass", "cotton", "linen", "cast iron", "wood", "ceramic", "hemp", "natural fiber"],
        "weight": 0.125,
        "description": "Sustainable natural raw materials (glass, bamboo, steel, cotton)"
    },
    "chemical_free": {
        "label": "Chemical-Free",
        "keywords": ["bpa-free", "bpa free", "non-toxic", "chemical-free", "pfas-free", "pfoa-free", "ptfe-free", "lead-free", "paraben free", "phthalate free"],
        "weight": 0.125,
        "description": "Freedom from fluorinated chemicals (PFAS/PTFE), BPA, and heavy metals"
    },
    "plastic_free": {
        "label": "Plastic-Free",
        "keywords": ["plastic-free", "plastic free", "zero plastic", "no plastic", "plastic-free packaging"],
        "weight": 0.125,
        "description": "Plastic-free construction and zero-plastic packaging"
    },
    "fair_trade": {
        "label": "Fair-Trade",
        "keywords": ["fair trade", "fair-trade", "ethically made", "fair trade certified", "artisan crafted"],
        "weight": 0.125,
        "description": "Fair-Trade certification and ethical manufacturing labor standards"
    }
}


class SustainabilityScorer:
    """Computes EcoRank Sustainability Proxy Scores from product text metadata."""

    def __init__(self):
        self.product_scores = {}  # asin -> {total_score, breakdown}
        self.indicators = ENVIRONMENTAL_INDICATORS

    def compute_indicator_score(self, text: str, keywords: list) -> float:
        """
        Score dimension using a saturation curve with diminishing returns and negation filtering.
        Prevents false positives (e.g., 'not organic', 'non-biodegradable', 'contains plastic').
        Score = 1 - exp(-0.8 * valid_count), where valid_count is un-negated keyword occurrences.
        """
        if not text:
            return 0.0
        text_lower = text.lower()

        negation_prefix = r'(?:not|non|no|without|never|un|fake|synthetic|contains)\s+(?:\w+\s+){0,2}'
        
        valid_count = 0
        for kw in keywords:
            kw_regex = r'\b' + re.escape(kw) + r'\b'
            matches = list(re.finditer(kw_regex, text_lower))
            for m in matches:
                start = max(0, m.start() - 30)
                prefix = text_lower[start:m.start()]
                if re.search(negation_prefix + r'$', prefix):
                    continue  # Skip negated occurrences like 'not organic' or 'contains plastic'
                valid_count += 1

        if valid_count == 0:
            return 0.0
        # Diminishing-returns saturation curve (lambda = 0.8)
        score = 1.0 - np.exp(-0.8 * valid_count)
        return min(float(score), 1.0)

    def score_product(self, product: dict) -> dict:
        """Compute EcoRank Sustainability Proxy Score for one product."""
        content = (
            str(product.get('title', '')) + ' ' +
            ' '.join(product.get('features', [])) + ' ' +
            ' '.join(product.get('description', []))
        ).lower()

        total_score = 0.0
        breakdown = {}
        for dim_key, dim_config in self.indicators.items():
            score = self.compute_indicator_score(content, dim_config['keywords'])
            weighted = score * dim_config['weight']
            total_score += weighted
            breakdown[dim_key] = {
                "label": dim_config['label'],
                "raw_score": round(score, 4),
                "weight": dim_config['weight'],
                "weighted_score": round(weighted, 4),
                "description": dim_config['description']
            }

        return {
            "total_score": round(min(total_score, 1.0), 4),
            "metric_name": "EcoRank Sustainability Proxy Score",
            "breakdown": breakdown
        }

    def fit(self, metadata_df: pd.DataFrame) -> pd.DataFrame:
        """Score all products in the metadata."""
        results = []
        for _, row in metadata_df.iterrows():
            product_dict = row.to_dict()
            if isinstance(product_dict.get('features'), str):
                product_dict['features'] = [product_dict['features']]
            if isinstance(product_dict.get('description'), str):
                product_dict['description'] = [product_dict['description']]

            score_result = self.score_product(product_dict)
            self.product_scores[row['parent_asin']] = score_result
            results.append({
                "parent_asin": row['parent_asin'],
                "sustainability_score": score_result['total_score'],
                **{f"eco_{k}": v['raw_score'] for k, v in score_result['breakdown'].items()}
            })

        scores_df = pd.DataFrame(results)
        metadata_df = metadata_df.merge(scores_df, on='parent_asin', how='left')
        metadata_df['sustainability_score'] = metadata_df['sustainability_score'].fillna(0.0)

        logger.info(f"Scored {len(results)} products across 8 environmental indicators.")
        logger.info(f"Avg EcoRank Sustainability Proxy Score: {metadata_df['sustainability_score'].mean():.4f}")
        return metadata_df

    def get_score(self, product_id: str) -> dict:
        return self.product_scores.get(product_id, {"total_score": 0.0, "breakdown": {}})

    def get_score_normalized(self, product_id: str) -> float:
        return self.product_scores.get(product_id, {}).get("total_score", 0.0)

    def get_top_sustainable(self, n: int = 10) -> list:
        sorted_scores = sorted(
            self.product_scores.items(),
            key=lambda x: x[1]['total_score'],
            reverse=True
        )
        return [{"product_id": k, "score": v['total_score']} for k, v in sorted_scores[:n]]

    def get_distribution(self) -> dict:
        scores = [v['total_score'] for v in self.product_scores.values()]
        if not scores:
            return {}
        return {
            "mean": float(np.mean(scores)),
            "std": float(np.std(scores)),
            "min": float(np.min(scores)),
            "max": float(np.max(scores)),
            "percentiles": {
                "25": float(np.percentile(scores, 25)),
                "50": float(np.percentile(scores, 50)),
                "75": float(np.percentile(scores, 75))
            }
        }

    def save(self):
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.product_scores, MODELS_DIR / "sustainability_scores.pkl")
        logger.info("Sustainability scorer saved.")

    def load(self):
        self.product_scores = joblib.load(MODELS_DIR / "sustainability_scores.pkl")
        logger.info("Sustainability scorer loaded.")
        return self

    def is_fitted(self) -> bool:
        return len(self.product_scores) > 0
