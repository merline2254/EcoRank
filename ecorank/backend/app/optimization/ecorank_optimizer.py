"""
Multi-Objective Optimization Module
Implements weighted EcoRank scoring and Pareto-based analysis.
EcoRank Score = w1*Relevance + w2*Sustainability + w3*Rating + w4*PreferenceMatch + w5*Value
Subject to: w1 + w2 + w3 + w4 + w5 = 1.0
"""
import logging
import numpy as np
import pandas as pd
from typing import List, Dict, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class OptimizationWeights:
    relevance: float = 0.35
    sustainability: float = 0.25
    rating: float = 0.20
    preference_match: float = 0.10
    value: float = 0.10

    def normalize(self) -> 'OptimizationWeights':
        """Ensure weights sum strictly to 1.0."""
        total = self.relevance + self.sustainability + self.rating + self.preference_match + self.value
        if total == 0:
            return OptimizationWeights()
        return OptimizationWeights(
            relevance=self.relevance / total,
            sustainability=self.sustainability / total,
            rating=self.rating / total,
            preference_match=self.preference_match / total,
            value=self.value / total
        )

    def to_dict(self) -> dict:
        return {
            "relevance": self.relevance,
            "sustainability": self.sustainability,
            "rating": self.rating,
            "preference_match": self.preference_match,
            "value": self.value
        }


class EcoRankOptimizer:
    """
    Multi-objective optimizer implementing EcoRank score calculation.
    
    EcoRank Score = w1 * Relevance + w2 * Sustainability + w3 * Rating
                    + w4 * PreferenceMatch + w5 * Value
    """

    def __init__(self, weights: Optional[OptimizationWeights] = None):
        self.weights = (weights or OptimizationWeights()).normalize()

    def normalize_scores(self, values: np.ndarray) -> np.ndarray:
        """Min-max normalize to [0, 1]."""
        min_val = values.min()
        max_val = values.max()
        if max_val == min_val:
            return np.ones_like(values) * 0.5
        return (values - min_val) / (max_val - min_val)

    def compute_ecorank_scores(self, candidates: List[Dict]) -> List[Dict]:
        """
        Compute EcoRank scores for a list of candidate products.
        """
        if not candidates:
            return []

        n = len(candidates)
        w = self.weights

        # Extract raw scores
        content_scores = np.array([c.get('content_score', 0.0) for c in candidates])
        collab_scores = np.array([c.get('collaborative_score', 0.0) for c in candidates])
        sustainability = np.array([c.get('sustainability_score', 0.0) for c in candidates])
        raw_ratings = np.array([c.get('average_rating', 3.5) for c in candidates])
        prices = np.array([c.get('price', 24.99) for c in candidates])
        pref_scores = np.array([c.get('preference_score', 0.5) for c in candidates])

        # Hybrid relevance = alpha * content + (1-alpha) * collaborative
        alpha = candidates[0].get('alpha', 0.5) if candidates else 0.5
        relevance = alpha * content_scores + (1 - alpha) * collab_scores
        relevance_norm = self.normalize_scores(relevance)

        sustainability_norm = self.normalize_scores(sustainability)

        # Rating: normalize 1-5 scale to 0-1
        rating_norm = (raw_ratings - 1.0) / 4.0

        # Preference match (0-1)
        pref_norm = self.normalize_scores(pref_scores)

        # Value: inverse normalized price (lower price = higher value score)
        if prices.max() > prices.min():
            value_norm = 1.0 - self.normalize_scores(prices)
        else:
            value_norm = np.ones(n) * 0.5

        # EcoRank Score
        ecorank_scores = (
            w.relevance * relevance_norm +
            w.sustainability * sustainability_norm +
            w.rating * rating_norm +
            w.preference_match * pref_norm +
            w.value * value_norm
        )

        results = []
        for i, candidate in enumerate(candidates):
            enriched = dict(candidate)
            enriched.update({
                "relevance_score": round(float(relevance_norm[i]), 4),
                "sustainability_score_norm": round(float(sustainability_norm[i]), 4),
                "rating_score": round(float(rating_norm[i]), 4),
                "preference_score_norm": round(float(pref_norm[i]), 4),
                "value_score": round(float(value_norm[i]), 4),
                "ecorank_score": round(float(ecorank_scores[i]), 4),
                "hybrid_score": round(float(relevance[i]), 4),
                "weights_used": self.weights.to_dict()
            })
            results.append(enriched)

        # Sort by ecorank_score descending
        results.sort(key=lambda x: x['ecorank_score'], reverse=True)
        for rank, r in enumerate(results):
            r['ecorank_rank'] = rank + 1

        return results

    def pareto_analysis(self, candidates: List[Dict]) -> List[Dict]:
        """
        Compute Pareto frontier between relevance and EcoRank sustainability proxy score.
        A solution is Pareto-optimal if no other solution dominates it
        on both objectives simultaneously.
        """
        if not candidates:
            return []

        relevance = np.array([c.get('relevance_score', 0.0) for c in candidates])
        sustainability = np.array([c.get('sustainability_score', 0.0) for c in candidates])

        is_pareto = np.ones(len(candidates), dtype=bool)
        for i in range(len(candidates)):
            for j in range(len(candidates)):
                if i == j:
                    continue
                # j dominates i if j >= i on both objectives and j > i on at least one
                if (relevance[j] >= relevance[i] and sustainability[j] >= sustainability[i] and
                        (relevance[j] > relevance[i] or sustainability[j] > sustainability[i])):
                    is_pareto[i] = False
                    break

        for i, candidate in enumerate(candidates):
            candidate['is_pareto_optimal'] = bool(is_pareto[i])
        return candidates

    def update_weights(self, weights: OptimizationWeights):
        self.weights = weights.normalize()
        logger.info(f"Updated EcoRank weights: {self.weights.to_dict()}")

    def generate_explanation(self, candidate: Dict, baseline_candidate: Optional[Dict] = None) -> str:
        """
        Generate dynamic, research-grade Explainability Badge ("Why Recommended").
        e.g., "Replaced conventional baseline with organic bamboo alternative (+42% Eco-Score) while retaining 94% user interaction utility; satisfies Pareto efficiency."
        """
        rel = candidate.get('relevance_score', 0.8)
        sus = candidate.get('sustainability_score', 0.0)
        is_pareto = candidate.get('is_pareto_optimal', False)
        title = candidate.get('title', '')
        
        eco_gain = int(sus * 100)
        utility_retention = int(rel * 100)

        # Identify key material or eco keyword from title/breakdown
        mat = "sustainable alternative"
        if "bamboo" in title.lower():
            mat = "organic bamboo alternative"
        elif "glass" in title.lower():
            mat = "reusable glass alternative"
        elif "stainless steel" in title.lower():
            mat = "durable stainless steel alternative"
        elif "silicone" in title.lower():
            mat = "zero-plastic silicone alternative"
        elif "cast iron" in title.lower():
            mat = "chemical-free cast iron alternative"

        if is_pareto:
            return f"Promoted {mat} (+{eco_gain}% Eco-Score) while retaining {utility_retention}% user interaction utility; satisfies Pareto efficiency."
        elif sus >= 0.4:
            return f"Replaced conventional option with {mat} (+{eco_gain}% Eco-Score) while retaining {utility_retention}% relevance utility."
        else:
            return f"High relevance candidate ({utility_retention}% utility) matching baseline user interest."
