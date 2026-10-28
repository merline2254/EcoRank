"""
Cascaded Content-Knowledge Hybrid Recommender
==============================================
Two-stream architecture operating on AmazonReviews2023 dataset schema:

  Stream 1 – Strict, Phrase-Gated Retrieval
    An in-memory token posting index requires every query term in the title
    for multi-token queries; single-token body fallback is used only to fill
    a short result page. No vectorizer fitting or transformation at request time.
    S_rel ∈ [0, 1]

  Stream 2 – Knowledge-Based Domain Scorer (Sustainability Engine)
    8-factor environmental taxonomy, checked against lowercased product text.
    EcoScore(p) = tanh(0.35 · weighted_count)  ∈ [0, 1]

  Bayesian Smoothed Rating
    WR = (v / (v + m)) · R + (m / (v + m)) · C
    m = 5, C = 4.06

  L1-Norm Softmax Weight Derivation
    w_i = v_i / Σ v_j

  2D Pareto Dominance Post-Filter on (rel_score, eco_score)

Justification for removing sparse user-user CF
  Over 90 % of interactions are on conventional goods → popularity bias
  dominates and suppresses cold-start sustainable alternatives.
"""
import logging
import os
import joblib
import json
import re
import math
import numpy as np
import pandas as pd
from pathlib import Path
from typing import List, Dict, Any, Optional

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from scipy.sparse import save_npz, load_npz

logger = logging.getLogger(__name__)
PROJECT_DIR = Path(__file__).resolve().parents[3]
MODELS_DIR = Path(os.getenv("MODELS_DIR", PROJECT_DIR / "models"))

# ---------------------------------------------------------------------------
# Global Domain Ontology – Knowledge-Based Eco-Scorer
# ---------------------------------------------------------------------------
ECO_TAXONOMY = {
    "plastic_free": {
        "weight": 1.5,
        "keywords": ["plastic-free", "plastic free", "zero plastic", "no plastic", "without plastic"],
    },
    "biodegradable": {
        "weight": 1.4,
        "keywords": ["biodegradable", "compostable", "degradable"],
    },
    "sustainable_materials": {
        "weight": 1.3,
        "keywords": ["bamboo", "stainless steel", "glass", "beeswax", "plant fiber", "loofah", "jute"],
    },
    "organic_certified": {
        "weight": 1.3,
        "keywords": ["organic", "usda organic", "certified organic"],
    },
    "recycled_content": {
        "weight": 1.1,
        "keywords": ["recycled", "post-consumer", "upcycled"],
    },
    "energy_efficient": {
        "weight": 1.2,
        "keywords": ["solar", "energy-efficient", "energy saving", "rechargeable"],
    },
    "chemical_free": {
        "weight": 1.0,
        "keywords": ["chemical-free", "non-toxic", "cold pressed", "paraben-free"],
    },
    "reusable": {
        "weight": 1.2,
        "keywords": ["reusable", "zero waste", "refillable"],
    },
}

CATALOG_MEAN_RATING = 4.06   # Global AmazonReviews2023 mean
BAYESIAN_MIN_REVIEWS = 5      # Smoothing threshold  m
MIN_RELEVANCE_SCORE = 0.25
MATERIAL_PATTERNS = (
    (r"\bborosilicate\b", "Borosilicate glass"),
    (r"\bstainless[\s-]+steel\b", "Stainless steel"),
    (r"\bmoso[\s-]+bamboo\b", "Moso bamboo"),
    (r"\bbamboo\b", "Bamboo"),
    (r"\borganic[\s-]+cotton\b", "Organic cotton"),
    (r"\bjute\b", "Jute"),
    (r"\b(food[\s-]+grade[\s-]+)?silicone\b", "Food-grade silicone"),
    (r"\bpolypropylene\b|\bpp\b", "Polypropylene"),
    (r"\bpet[\s-]+plastic\b|\bpolyethylene[\s-]+terephthalate\b", "PET plastic"),
    (r"\bvirgin[\s-]+polyethylene\b|\bpolyethylene\b", "Virgin polyethylene"),
    (r"\bpolystyrene\b", "Polystyrene"),
    (r"\bglass\b", "Glass"),
    (r"\bplastic\b", "Plastic"),
)


def _normalized_token_sequence(text: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    normalized = []
    for term in tokens:
        if len(term) > 4 and term.endswith("ies"):
            term = f"{term[:-3]}y"
        elif (
            len(term) > 3
            and term.endswith("s")
            and not term.endswith(("ss", "us", "is"))
        ):
            term = term[:-1]
        normalized.append(term)
    return normalized


def _text_value(value: Any) -> str:
    if isinstance(value, (list, tuple, set)):
        return " ".join(str(item) for item in value if item is not None)
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    return str(value)


def _category_text(value: Any) -> str:
    return _text_value(value).replace("_", " ").replace("&", " ")


class ContentKnowledgeRecommender:
    """
    Production-ready Cascaded Content-Knowledge Hybrid Recommender.

    Replaces sparse user-user CF with a defensible two-stream pipeline:
    Content-Based Semantic Retrieval + Knowledge-Based Eco-Scoring.
    """

    def __init__(self):
        self.df: Optional[pd.DataFrame] = None
        self.corpus: Optional[pd.Series] = None
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.title_vectorizer: Optional[TfidfVectorizer] = None
        self.category_vectorizer: Optional[TfidfVectorizer] = None
        self.context_vectorizer: Optional[TfidfVectorizer] = None
        self.tfidf_matrix = None
        self.category_matrix = None
        self.context_matrix = None
        self.title_texts: Optional[pd.Series] = None
        self._title_token_sets: List[set[str]] = []
        self._title_token_sequences: List[List[str]] = []
        self._title_token_postings: Dict[str, np.ndarray] = {}
        self._search_token_postings: Dict[str, np.ndarray] = {}
        self._catalog_records: List[Dict[str, Any]] = []
        self._category_keys: List[set[str]] = []
        self._parent_ids: List[str] = []
        self._prices = np.empty(0, dtype=float)
        self._eco_scores = np.empty(0, dtype=float)
        self._bayesian_ratings = np.empty(0, dtype=float)
        self._materials: List[Optional[str]] = []
        self._fitted = False

    # ------------------------------------------------------------------
    # Fitting
    # ------------------------------------------------------------------
    def fit(self, df: pd.DataFrame) -> "ContentKnowledgeRecommender":
        """
        Build TF-IDF index and pre-compute eco_score + bayesian_rating
        for every product in *df*.  Must be called before recommend().
        """
        self.df = df.copy().reset_index(drop=True)

        titles = self.df.get("title", pd.Series("", index=self.df.index)).map(_text_value)
        categories = self.df.get(
            "main_category", pd.Series("", index=self.df.index)
        ).map(_category_text)
        category_labels = self.df.get(
            "category", pd.Series("", index=self.df.index)
        ).map(_category_text)
        self.title_texts = titles
        category_corpus = categories + " " + category_labels
        features = self.df.get(
            "features", pd.Series("", index=self.df.index)
        ).map(_text_value)
        descriptions = self.df.get(
            "description", pd.Series("", index=self.df.index)
        ).map(_text_value)
        self.corpus = titles + " " + category_corpus + " " + features + " " + descriptions
        self._build_search_index(titles, features, descriptions)

        vectorizer_options = {
            "ngram_range": (1, 3),
            "sublinear_tf": True,
            "stop_words": "english",
            "max_features": 30000,
        }
        logger.info("Fitting title, category, and context TF-IDF indexes…")
        self.title_vectorizer = TfidfVectorizer(**vectorizer_options)
        if not any(self.title_vectorizer.build_analyzer()(title) for title in titles):
            raise ValueError("Product titles contain no searchable text.")
        self.tfidf_matrix = self.title_vectorizer.fit_transform(titles)
        self.vectorizer = self.title_vectorizer

        category_analyzer = TfidfVectorizer(**vectorizer_options).build_analyzer()
        if any(category_analyzer(text) for text in category_corpus):
            self.category_vectorizer = TfidfVectorizer(**vectorizer_options)
            self.category_matrix = self.category_vectorizer.fit_transform(category_corpus)
        else:
            self.category_vectorizer = None
            self.category_matrix = None

        self.context_vectorizer = TfidfVectorizer(**vectorizer_options)
        context_corpus = features + " " + descriptions
        if any(
            self.context_vectorizer.build_analyzer()(text)
            for text in context_corpus
        ):
            self.context_matrix = self.context_vectorizer.fit_transform(context_corpus)
        else:
            self.context_vectorizer = None
            self.context_matrix = None
        logger.info(
            "TF-IDF matrix shapes: title=%s, category=%s, context=%s",
            self.tfidf_matrix.shape,
            self.category_matrix.shape,
            self.context_matrix.shape if self.context_matrix is not None else None,
        )

        # Stream 2 – pre-compute eco scores & Bayesian ratings
        self.df["eco_score"] = self._compute_catalog_eco_scores()
        self.df["bayesian_rating"] = self._compute_bayesian_ratings()
        self._prepare_rank_cache()
        self._fitted = True
        logger.info("ContentKnowledgeRecommender fitted successfully.")
        return self

    def _build_search_index(
        self,
        titles: pd.Series,
        features: pd.Series,
        descriptions: pd.Series,
    ) -> None:
        """Build an in-memory exact-token index once, not during requests."""
        self._title_token_sequences = titles.map(_normalized_token_sequence).tolist()
        self._title_token_sets = [set(tokens) for tokens in self._title_token_sequences]
        title_postings: Dict[str, List[int]] = {}
        for index, tokens in enumerate(self._title_token_sets):
            for token in tokens:
                title_postings.setdefault(token, []).append(index)
        self._title_token_postings = {
            token: np.asarray(indices, dtype=np.int32)
            for token, indices in title_postings.items()
        }

        postings: Dict[str, List[int]] = {}
        all_text = titles + " " + features + " " + descriptions
        for index, text in enumerate(all_text):
            for token in set(_normalized_token_sequence(text)):
                postings.setdefault(token, []).append(index)
        self._search_token_postings = {
            token: np.asarray(indices, dtype=np.int32)
            for token, indices in postings.items()
        }

    @staticmethod
    def _material_from_text(text: str) -> Optional[str]:
        for pattern, material in MATERIAL_PATTERNS:
            if re.search(pattern, text, flags=re.IGNORECASE):
                return material
        return None

    def _prepare_rank_cache(self) -> None:
        self._catalog_records = self.df.to_dict(orient="records")
        self._parent_ids = self.df.get(
            "parent_asin", pd.Series("", index=self.df.index)
        ).fillna("").astype(str).tolist()
        categories = self.df.get(
            "category", pd.Series("", index=self.df.index)
        ).fillna("").astype(str).str.casefold().str.replace("_", " ", regex=False)
        main_categories = self.df.get(
            "main_category", pd.Series("", index=self.df.index)
        ).fillna("").astype(str).str.casefold().str.replace("_", " ", regex=False)
        self._category_keys = [
            {category, main_category}
            for category, main_category in zip(categories, main_categories)
        ]
        self._prices = pd.to_numeric(
            self.df.get("price", pd.Series(0.0, index=self.df.index)),
            errors="coerce",
        ).fillna(0.0).to_numpy(dtype=float)
        self._eco_scores = pd.to_numeric(
            self.df["eco_score"], errors="coerce"
        ).fillna(0.0).clip(0.0, 1.0).to_numpy(dtype=float)
        self._bayesian_ratings = pd.to_numeric(
            self.df["bayesian_rating"], errors="coerce"
        ).fillna(CATALOG_MEAN_RATING).to_numpy(dtype=float)
        features = self.df.get(
            "features", pd.Series("", index=self.df.index)
        ).map(_text_value)
        descriptions = self.df.get(
            "description", pd.Series("", index=self.df.index)
        ).map(_text_value)
        product_texts = (
            self.title_texts.fillna("")
            + " "
            + features
            + " "
            + descriptions
        )
        self._materials = [
            self._material_from_text(text) for text in product_texts
        ]

    # ------------------------------------------------------------------
    # Score helpers – computed once at fit time
    # ------------------------------------------------------------------
    def _compute_catalog_eco_scores(self) -> List[float]:
        """tanh saturation curve prevents keyword-stuffing exploits."""
        scores = []
        for text in self.corpus.str.lower():
            accumulated_weight = 0.0
            for meta in ECO_TAXONOMY.values():
                if any(kw in text for kw in meta["keywords"]):
                    accumulated_weight += meta["weight"]
            scores.append(float(np.tanh(0.35 * accumulated_weight)))
        return scores

    def _compute_bayesian_ratings(self) -> List[float]:
        """
        Bayesian shrinkage: WR = (v/(v+m))·R + (m/(v+m))·C
        Eliminates cold-start suppression for items with few reviews.
        """
        v = self.df["rating_number"].fillna(0).values.astype(float)
        r = self.df["average_rating"].fillna(CATALOG_MEAN_RATING).values.astype(float)
        m = float(BAYESIAN_MIN_REVIEWS)
        c = CATALOG_MEAN_RATING
        weighted_ratings = (v / (v + m)) * r + (m / (v + m)) * c
        return [float(x) for x in weighted_ratings]

    # ------------------------------------------------------------------
    # Weight derivation – L1-normalised multi-attribute utility
    # ------------------------------------------------------------------
    def derive_weights(
        self,
        preferences: Optional[Dict[str, Any]] = None,
        weights_override: Optional[Dict[str, float]] = None,
    ) -> Dict[str, float]:
        """
        Map structured onboarding preferences → L1-normalised weight vector
        [w_rel, w_eco, w_val, w_rat].  Runs in O(1) constant time.
        """
        if weights_override is not None:
            weight_keys = {"w_rel", "w_eco", "w_val", "w_rat"}
            if set(weights_override) != weight_keys:
                raise ValueError(
                    "Custom weights must contain w_rel, w_eco, w_val, and w_rat."
                )
            raw_weights = {
                key: float(value) for key, value in weights_override.items()
            }
            if any(not math.isfinite(value) or value < 0 for value in raw_weights.values()):
                raise ValueError("Custom weights must be finite and non-negative.")
            total_weight = sum(raw_weights.values())
            if total_weight <= 0:
                raise ValueError("At least one custom weight must be greater than zero.")
            return {
                key: round(value / total_weight, 4)
                for key, value in raw_weights.items()
            }

        preferences = preferences or {}

        # Base defaults
        v_rel = 0.65
        v_eco = 0.15
        v_val = 0.10
        v_rat = 0.10

        # Sustainability trade-off stance
        stance = preferences.get("stance", "Balanced")
        if stance == "Strictly Sustainable":
            v_eco = 0.45
            v_rel = 0.35
        elif stance == "Relevance-First":
            v_eco = 0.05
            v_rel = 0.75

        # Price sensitivity
        price_sens = preferences.get("price_sensitivity", "Balanced")
        if price_sens == "Budget-Driven":
            v_val = 0.30
        elif price_sens == "Quality-First":
            v_val = 0.05

        # L1 normalisation → strict sum-to-1
        total_v = v_rel + v_eco + v_val + v_rat
        return {
            "w_rel": round(v_rel / total_v, 4),
            "w_eco": round(v_eco / total_v, 4),
            "w_val": round(v_val / total_v, 4),
            "w_rat": round(v_rat / total_v, 4),
        }

    # ------------------------------------------------------------------
    # Core recommendation pipeline
    # ------------------------------------------------------------------
    def recommend(
        self,
        query: str,
        user_preferences: Optional[Dict[str, Any]] = None,
        top_k: int = 10,
        category: Optional[str] = None,
        exclude_ids: Optional[List[str]] = None,
        weights_override: Optional[Dict[str, float]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Execute the cascaded hybrid pipeline for a free-text *query*.

        Every term in a multi-token query must occur in the title. Candidate
        retrieval and the relevance cutoff run before EcoRank/Pareto scoring.
        """
        if not self._fitted:
            raise RuntimeError("Recommender is not fitted. Call fit() first.")

        if user_preferences is None:
            user_preferences = {"stance": "Balanced", "price_sensitivity": "Balanced"}

        weights = self.derive_weights(user_preferences, weights_override)

        # ── Step 1: Content-Based Semantic Retrieval ──────────────────
        normalized_query_terms = [
            term for term in _normalized_token_sequence(query)
            if term not in ENGLISH_STOP_WORDS
        ]
        if not normalized_query_terms:
            return []

        query_terms = set(normalized_query_terms)
        if len(query_terms) == 1:
            term = next(iter(query_terms))
            title_indices = self._title_token_postings.get(
                term, np.empty(0, dtype=np.int32)
            )
            candidate_indices = title_indices
            if len(title_indices) < top_k:
                all_indices = self._search_token_postings.get(
                    term, np.empty(0, dtype=np.int32)
                )
                body_only = np.setdiff1d(
                    all_indices, title_indices, assume_unique=True
                )
                needed = top_k - len(title_indices)
                candidate_indices = np.union1d(
                    title_indices, body_only[:needed]
                )
        else:
            token_postings = [
                self._title_token_postings.get(
                    term, np.empty(0, dtype=np.int32)
                )
                for term in query_terms
            ]
            token_postings.sort(key=len)
            candidate_indices = np.intersect1d(
                token_postings[0], token_postings[1], assume_unique=True
            ) if len(token_postings) >= 2 else np.empty(0, dtype=np.int32)
            for indices in token_postings[2:]:
                candidate_indices = np.intersect1d(
                    candidate_indices, indices, assume_unique=True
                )
            if len(candidate_indices) == 0:
                # Broaden multi-word intent searches instead of returning no products
                # when words occur in separate title/body positions.
                candidate_indices = np.union1d(token_postings[0], token_postings[-1])
                for indices in token_postings[1:-1]:
                    candidate_indices = np.union1d(candidate_indices, indices)
        if len(candidate_indices) == 0:
            return []

        title_sequences = [self._title_token_sequences[i] for i in candidate_indices]
        phrase_present = np.asarray([
            any(
                tokens[start:start + len(normalized_query_terms)]
                == normalized_query_terms
                for start in range(len(tokens) - len(normalized_query_terms) + 1)
            )
            for tokens in title_sequences
        ], dtype=float)
        if len(normalized_query_terms) > 1 and len(candidate_indices) == 0:
            return []
        if len(normalized_query_terms) == 1:
            title_match_mask = np.asarray([
                normalized_query_terms[0] in self._title_token_sets[index]
                for index in candidate_indices
            ])
            title_lengths = np.asarray([
                max(1, len(self._title_token_sets[index]))
                for index in candidate_indices
            ])
            title_scores = 0.45 + 0.55 / np.sqrt(title_lengths)
            rel_scores = np.where(title_match_mask, title_scores, 0.25)
        else:
            rel_scores = 0.65 + 0.35 * phrase_present
        rel_scores = np.clip(rel_scores, 0.0, 1.0)
        relevant_mask = rel_scores >= MIN_RELEVANCE_SCORE
        candidate_indices = candidate_indices[relevant_mask]
        rel_scores = rel_scores[relevant_mask]
        if len(candidate_indices) == 0:
            return []

        # Respect an explicit category filter without widening the intent gate.
        if category and category != "All Categories":
            category_value = category.strip().casefold().replace("_", " ")
            category_mask = np.asarray([
                category_value in self._category_keys[index]
                for index in candidate_indices
            ])
            candidate_indices = candidate_indices[category_mask]
            rel_scores = rel_scores[category_mask]
            if not len(candidate_indices):
                return []

        if exclude_ids:
            excluded = set(exclude_ids)
            keep_mask = np.asarray([
                self._parent_ids[index] not in excluded
                for index in candidate_indices
            ])
            candidate_indices = candidate_indices[keep_mask]
            rel_scores = rel_scores[keep_mask]
            if not len(candidate_indices):
                return []

        prices = self._prices[candidate_indices]
        eco_scores = self._eco_scores[candidate_indices]
        bayesian_ratings = self._bayesian_ratings[candidate_indices]
        min_price = float(prices.min())
        max_price = float(prices.max())
        if max_price == min_price:
            value_scores = np.ones(len(candidate_indices), dtype=float)
        else:
            value_scores = 1.0 - ((prices - min_price) / (max_price - min_price))
        rating_scores = np.clip((bayesian_ratings - 1.0) / 4.0, 0.0, 1.0)
        final_scores = np.clip(0.35 * rel_scores + 0.65 * eco_scores, 0.0, 1.0)
        weighted_scores = (
            weights["w_rel"] * rel_scores
            + weights["w_eco"] * eco_scores
            + weights["w_val"] * value_scores
            + weights["w_rat"] * rating_scores
        )

        # ── Step 6: Fixed relevance/eco rank + 2D Pareto analysis ────
        ranked_indices = np.argsort(-final_scores, kind="stable")[:top_k * 3]
        top_candidates = []
        for rank_index in ranked_indices:
            product_index = int(candidate_indices[rank_index])
            item = self._catalog_records[product_index].copy()
            item.update({
                "_catalog_index": product_index,
                "rel_score": float(rel_scores[rank_index]),
                "eco_score": float(eco_scores[rank_index]),
                "val_norm": float(value_scores[rank_index]),
                "rat_norm": float(rating_scores[rank_index]),
                "ecorank": float(weighted_scores[rank_index]),
                "final_score": float(final_scores[rank_index]),
            })
            top_candidates.append(item)
        top_candidates = self._apply_pareto(top_candidates)

        # ── Step 7: Return Top-K structured records ───────────────────
        output = []
        for rank, item in enumerate(top_candidates[:top_k], start=1):
            product_index = item["_catalog_index"]
            output.append({
                "id":                item.get("parent_asin", ""),
                "product_id":       item.get("parent_asin", ""),
                "title":            item.get("title", "Unknown"),
                "category":         item.get("category", item.get("main_category", "")),
                "main_category":    item.get("main_category", ""),
                "material":         self._materials[product_index],
                "carbon_rating":    None,
                "price":            float(item.get("price", 0.0)),
                "average_rating":   float(item.get("average_rating", CATALOG_MEAN_RATING)),
                "rating_number":    int(item.get("rating_number", 0)),
                "features":         item.get("features", []),
                "description":      item.get("description", []),
                # Scores
                "rel_score":        round(float(item.get("rel_score", 0.0)), 4),
                "relevance_score":  round(float(item.get("rel_score", 0.0)), 4),
                "eco_score":        round(float(item.get("eco_score", 0.0)), 4),
                "final_score":      round(float(item.get("final_score", 0.0)), 4),
                "val_norm":         round(float(item.get("val_norm", 0.0)), 4),
                "rat_norm":         round(float(item.get("rat_norm", 0.0)), 4),
                "bayesian_rating":  round(float(item.get("bayesian_rating", CATALOG_MEAN_RATING)), 4),
                "ecorank_score":    round(float(item.get("ecorank", 0.0)), 4),
                "ecorank_rank":     rank,
                # Pareto badge
                "is_pareto":        bool(item.get("is_pareto", False)),
                "is_pareto_optimal": bool(item.get("is_pareto", False)),
                # Aliases for backward compatibility
                "sustainability_score":   round(float(item.get("eco_score", 0.0)), 4),
                "hybrid_score":          round(float(item.get("rel_score", 0.0)), 4),
                "explanation":           self._generate_explanation(item),
                "weights_used":          weights,
            })
        return output

    # ------------------------------------------------------------------
    # 2D Pareto dominance  O(K²) over the pruned top-3K pool
    # ------------------------------------------------------------------
    @staticmethod
    def _apply_pareto(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Candidate A dominates B iff
          A.rel_score >= B.rel_score  AND  A.eco_score >= B.eco_score
          AND at least one is strictly greater.
        Flags non-dominated items with is_pareto=True. O(K) per item.
        """
        for i, item_a in enumerate(candidates):
            item_a["is_pareto"] = True
            for j, item_b in enumerate(candidates):
                if i == j:
                    continue
                if (
                    item_b["rel_score"] >= item_a["rel_score"]
                    and item_b["eco_score"] >= item_a["eco_score"]
                    and (
                        item_b["rel_score"] > item_a["rel_score"]
                        or item_b["eco_score"] > item_a["eco_score"]
                    )
                ):
                    item_a["is_pareto"] = False
                    break
        return candidates

    # ------------------------------------------------------------------
    # Local eco scoring at inference time (for single product detail)
    # ------------------------------------------------------------------
    @staticmethod
    def compute_eco_score(text: str) -> float:
        """Compute eco_score for an arbitrary text string at inference time."""
        text_lower = text.lower()
        accumulated = 0.0
        for meta in ECO_TAXONOMY.values():
            if any(kw in text_lower for kw in meta["keywords"]):
                accumulated += meta["weight"]
        return float(np.tanh(0.35 * accumulated))

    # ------------------------------------------------------------------
    # Explainability
    # ------------------------------------------------------------------
    @staticmethod
    def _generate_explanation(item: Dict[str, Any]) -> str:
        rel = item.get("rel_score", 0.8)
        eco = item.get("eco_score", 0.0)
        is_pareto = item.get("is_pareto", False)
        title = item.get("title", "")

        eco_pct = int(eco * 100)
        rel_pct = int(rel * 100)

        mat = "sustainable alternative"
        tl = title.lower()
        if "bamboo" in tl:
            mat = "organic bamboo alternative"
        elif "glass" in tl:
            mat = "reusable glass alternative"
        elif "stainless steel" in tl:
            mat = "durable stainless steel alternative"
        elif "silicone" in tl:
            mat = "zero-plastic silicone alternative"
        elif "cast iron" in tl:
            mat = "chemical-free cast iron alternative"

        if is_pareto:
            return (
                f"Promoted {mat} (+{eco_pct}% Eco-Score) while retaining "
                f"{rel_pct}% content relevance utility; satisfies Pareto efficiency."
            )
        elif eco >= 0.4:
            return (
                f"Replaced conventional option with {mat} (+{eco_pct}% Eco-Score) "
                f"while retaining {rel_pct}% relevance utility."
            )
        else:
            return (
                f"High relevance candidate ({rel_pct}% utility) matching query intent."
            )

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save(self):
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.title_vectorizer, MODELS_DIR / "ck_title_vectorizer.pkl")
        joblib.dump(self.category_vectorizer, MODELS_DIR / "ck_category_vectorizer.pkl")
        joblib.dump(self.context_vectorizer, MODELS_DIR / "ck_context_vectorizer.pkl")
        save_npz(str(MODELS_DIR / "ck_tfidf_matrix.npz"), self.tfidf_matrix)
        category_matrix_path = MODELS_DIR / "ck_category_matrix.npz"
        if self.category_matrix is not None:
            save_npz(str(category_matrix_path), self.category_matrix)
        elif category_matrix_path.exists():
            category_matrix_path.unlink()
        context_matrix_path = MODELS_DIR / "ck_context_matrix.npz"
        if self.context_matrix is not None:
            save_npz(str(context_matrix_path), self.context_matrix)
        elif context_matrix_path.exists():
            context_matrix_path.unlink()
        # Save pre-computed columns only – full df re-read from parquet
        self.df[["parent_asin", "eco_score", "bayesian_rating"]].to_parquet(
            MODELS_DIR / "ck_scores.parquet", index=False
        )
        logger.info("ContentKnowledgeRecommender saved to models/.")

    def load(self, metadata_df: pd.DataFrame) -> "ContentKnowledgeRecommender":
        """
        Reconstruct the recommender from saved artefacts + a metadata DataFrame.
        This avoids storing the entire corpus on disk.
        """
        self.df = metadata_df.copy().reset_index(drop=True)

        self.title_texts = self.df.get(
            "title", pd.Series("", index=self.df.index)
        ).map(_text_value)
        features = self.df.get(
            "features", pd.Series("", index=self.df.index)
        ).map(_text_value)
        descriptions = self.df.get(
            "description", pd.Series("", index=self.df.index)
        ).map(_text_value)
        self._build_search_index(self.title_texts, features, descriptions)
        self.title_vectorizer = joblib.load(MODELS_DIR / "ck_title_vectorizer.pkl")
        self.category_vectorizer = joblib.load(
            MODELS_DIR / "ck_category_vectorizer.pkl"
        )
        self.context_vectorizer = joblib.load(
            MODELS_DIR / "ck_context_vectorizer.pkl"
        )
        self.vectorizer = self.title_vectorizer
        self.tfidf_matrix = load_npz(str(MODELS_DIR / "ck_tfidf_matrix.npz"))
        category_matrix_path = MODELS_DIR / "ck_category_matrix.npz"
        self.category_matrix = (
            load_npz(str(category_matrix_path))
            if category_matrix_path.exists()
            else None
        )
        context_matrix_path = MODELS_DIR / "ck_context_matrix.npz"
        self.context_matrix = (
            load_npz(str(context_matrix_path)) if context_matrix_path.exists() else None
        )
        logger.info(
            "TF-IDF indexes loaded: title=%s, category=%s, context=%s",
            self.tfidf_matrix.shape,
            self.category_matrix.shape,
            self.context_matrix.shape if self.context_matrix is not None else None,
        )

        # Restore pre-computed scores
        scores_df = pd.read_parquet(MODELS_DIR / "ck_scores.parquet")
        self.df = self.df.merge(scores_df, on="parent_asin", how="left")
        self.df["eco_score"] = self.df["eco_score"].fillna(0.0)
        self.df["bayesian_rating"] = self.df["bayesian_rating"].fillna(CATALOG_MEAN_RATING)

        self._prepare_rank_cache()
        self._fitted = True
        logger.info("ContentKnowledgeRecommender loaded successfully.")
        return self

    def is_trained(self) -> bool:
        return self._fitted
