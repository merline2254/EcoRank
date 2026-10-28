"""Offline recommendation metrics using held-out positive interactions."""
import logging
import numpy as np
import pandas as pd
from typing import List, Dict, Tuple
from collections import defaultdict

logger = logging.getLogger(__name__)


def dcg_at_k(relevance_list: list, k: int) -> float:
    """Discounted Cumulative Gain at K."""
    relevance_list = relevance_list[:k]
    return sum(
        (2 ** rel - 1) / np.log2(rank + 2)
        for rank, rel in enumerate(relevance_list)
    )


def ndcg_at_k(recommended: list, relevant: set, k: int) -> float:
    """Normalized DCG at K."""
    relevance_list = [1 if item in relevant else 0 for item in recommended[:k]]
    ideal = sorted(relevance_list, reverse=True)
    dcg = dcg_at_k(relevance_list, k)
    idcg = dcg_at_k(ideal, k)
    return dcg / idcg if idcg > 0 else 0.0


def precision_at_k(recommended: list, relevant: set, k: int) -> float:
    hits = sum(1 for item in recommended[:k] if item in relevant)
    return hits / k


def recall_at_k(recommended: list, relevant: set, k: int) -> float:
    if not relevant:
        return 0.0
    hits = sum(1 for item in recommended[:k] if item in relevant)
    return hits / len(relevant)


def f1_at_k(recommended: list, relevant: set, k: int) -> float:
    p = precision_at_k(recommended, relevant, k)
    r = recall_at_k(recommended, relevant, k)
    if p + r == 0:
        return 0.0
    return 2 * p * r / (p + r)


def hit_rate_at_k(recommended: list, relevant: set, k: int) -> float:
    return 1.0 if any(item in relevant for item in recommended[:k]) else 0.0


class ModelEvaluator:
    """Evaluates recommenders against held-out positive interactions."""

    def __init__(self, k_values: List[int] = None, metadata_df: pd.DataFrame = None):
        self.k_values = k_values or [5, 10, 20]
        self.results = {}
        self.metadata_df = metadata_df
        # Build category lookup for relevance expansion
        self.item_category = {}
        if metadata_df is not None:
            self.item_category = dict(zip(
                metadata_df['parent_asin'],
                metadata_df['main_category']
            ))

    def create_leaveone_splits(self, reviews_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Leave-last-out split per user."""
        reviews_sorted = reviews_df.sort_values('sortTimestamp')
        test_rows = []
        train_rows = []

        for user_id, user_reviews in reviews_sorted.groupby('user_id'):
            if len(user_reviews) < 3:
                train_rows.append(user_reviews)
                continue
            test_rows.append(user_reviews.iloc[[-1]])
            train_rows.append(user_reviews.iloc[:-1])

        test_df = pd.concat(test_rows, ignore_index=True) if test_rows else pd.DataFrame()
        train_df = pd.concat(train_rows, ignore_index=True) if train_rows else reviews_df
        logger.info(f"Train: {len(train_df)} reviews, Test: {len(test_df)} reviews")
        return train_df, test_df

    def _sample_users(self, user_test: dict, max_users: int = 200) -> dict:
        if len(user_test) <= max_users:
            return user_test
        # Fixed seed for reproducible evaluation metrics
        rng = np.random.RandomState(42)
        sampled_keys = rng.choice(list(user_test.keys()), size=max_users, replace=False)
        return {k: user_test[k] for k in sampled_keys}

    def _expand_relevant_set(self, test_items: set, user_train_items: set,
                              train_df: pd.DataFrame, user_id: str) -> set:
        """Use actual held-out positives; do not infer labels from product metadata."""
        return set(test_items) - user_train_items

    def evaluate_popularity_baseline(self, train_df: pd.DataFrame, test_df: pd.DataFrame) -> Dict:
        """Evaluate a popularity baseline: recommend N most reviewed items."""
        test_df = test_df[test_df["rating"] >= 4.0]
        if test_df.empty:
            return {k: {} for k in self.k_values}
        item_counts = train_df['parent_asin'].value_counts()
        popular_items = list(item_counts.index)
        user_test = self._sample_users(test_df.groupby('user_id')['parent_asin'].apply(set).to_dict())
        user_train = train_df.groupby('user_id')['parent_asin'].apply(set).to_dict()
        sustainability_scores = None
        if self.metadata_df is not None and "sustainability_score" in self.metadata_df:
            sustainability_scores = self.metadata_df.set_index("parent_asin")[
                "sustainability_score"
            ]

        metrics_per_k = {}
        for k in self.k_values:
            precisions, recalls, f1s, ndcgs, hr, sustainability = [], [], [], [], [], []

            for user_id, test_items in user_test.items():
                train_items = user_train.get(user_id, set())
                relevant = self._expand_relevant_set(test_items, train_items, train_df, user_id)
                rec = [item for item in popular_items if item not in train_items][:k]
                precisions.append(precision_at_k(rec, relevant, k))
                recalls.append(recall_at_k(rec, relevant, k))
                f1s.append(f1_at_k(rec, relevant, k))
                ndcgs.append(ndcg_at_k(rec, relevant, k))
                hr.append(hit_rate_at_k(rec, relevant, k))
                if sustainability_scores is not None:
                    sustainability.append(
                        float(sustainability_scores.reindex(rec).fillna(0).mean())
                        if rec else 0.0
                    )

            metrics_per_k[k] = {
                f"Precision@{k}": round(np.mean(precisions), 4),
                f"Recall@{k}": round(np.mean(recalls), 4),
                f"F1@{k}": round(np.mean(f1s), 4),
                f"NDCG@{k}": round(np.mean(ndcgs), 4),
                f"HitRate@{k}": round(np.mean(hr), 4)
            }
            if sustainability:
                metrics_per_k[k][f"AvgSustainability@{k}"] = round(
                    float(np.mean(sustainability)), 4
                )
        return metrics_per_k

    def evaluate_content_based(self, cb_model, train_df: pd.DataFrame, test_df: pd.DataFrame) -> Dict:
        """Evaluate legacy content-based recommender on user train history."""
        test_df = test_df[test_df["rating"] >= 4.0]
        user_test = self._sample_users(test_df.groupby('user_id')['parent_asin'].apply(set).to_dict())
        user_train = train_df.groupby('user_id')['parent_asin'].apply(set).to_dict()

        metrics_per_k = {}
        for k in self.k_values:
            precisions, recalls, f1s, ndcgs, hr = [], [], [], [], []
            for user_id, test_items in user_test.items():
                train_items = user_train.get(user_id, set())
                if not train_items:
                    continue
                relevant = self._expand_relevant_set(test_items, train_items, train_df, user_id)
                item_scores = defaultdict(float)
                for item_id in train_items:
                    similar = cb_model.get_similar_products(item_id, top_k=50)
                    for r in similar:
                        if r['product_id'] not in train_items:
                            item_scores[r['product_id']] += r['content_score']

                sorted_recs = sorted(item_scores.items(), key=lambda x: x[1], reverse=True)
                rec_ids = [item_id for item_id, _ in sorted_recs[:k]]

                precisions.append(precision_at_k(rec_ids, relevant, k))
                recalls.append(recall_at_k(rec_ids, relevant, k))
                f1s.append(f1_at_k(rec_ids, relevant, k))
                ndcgs.append(ndcg_at_k(rec_ids, relevant, k))
                hr.append(hit_rate_at_k(rec_ids, relevant, k))

            metrics_per_k[k] = {
                f"Precision@{k}": round(np.mean(precisions), 4),
                f"Recall@{k}": round(np.mean(recalls), 4),
                f"F1@{k}": round(np.mean(f1s), 4),
                f"NDCG@{k}": round(np.mean(ndcgs), 4),
                f"HitRate@{k}": round(np.mean(hr), 4)
            }
        return metrics_per_k

    def evaluate_content_based_ck(
        self,
        ck_model,
        train_df: pd.DataFrame,
        test_df: pd.DataFrame,
        sample_queries: int = 200,
    ) -> Dict:
        """
        Evaluate the ContentKnowledgeRecommender using a query-based protocol.

        For each sampled user:
          - Extract a training-history item title as the query.
          - Run ck_model.recommend(query, top_k=k).
          - Exclude training-history items and check for held-out positives.
        """
        test_df = test_df[test_df["rating"] >= 4.0]
        if test_df.empty:
            return {k: {} for k in self.k_values}
        user_test  = self._sample_users(test_df.groupby('user_id')['parent_asin'].apply(set).to_dict(), max_users=sample_queries)
        user_train = train_df.groupby('user_id')['parent_asin'].apply(set).to_dict()

        # Build asin → title lookup from ck_model's internal df
        asin_to_title: Dict[str, str] = {}
        if hasattr(ck_model, 'df') and ck_model.df is not None:
            asin_to_title = dict(zip(ck_model.df['parent_asin'], ck_model.df['title']))
        sustainability_scores = None
        if self.metadata_df is not None and "sustainability_score" in self.metadata_df:
            sustainability_scores = self.metadata_df.set_index("parent_asin")[
                "sustainability_score"
            ]

        metrics_per_k = {}
        for k in self.k_values:
            precisions, recalls, f1s, ndcgs, hr, sus_scores = [], [], [], [], [], []

            for user_id, test_items in user_test.items():
                train_items = user_train.get(user_id, set())
                if not train_items:
                    continue
                relevant = self._expand_relevant_set(test_items, train_items, train_df, user_id)

                history = train_df[train_df["user_id"] == user_id].sort_values(
                    "sortTimestamp"
                )
                query_titles = [
                    asin_to_title[item_id]
                    for item_id in history["parent_asin"]
                    if item_id in asin_to_title
                ]
                if not query_titles:
                    continue
                query = " ".join(query_titles)

                try:
                    recs = ck_model.recommend(
                        query=query,
                        top_k=k,
                        exclude_ids=list(train_items),
                    )
                except (KeyError, ValueError):
                    continue

                rec_ids  = [r['product_id'] for r in recs]
                avg_sus = (
                    float(sustainability_scores.reindex(rec_ids).fillna(0).mean())
                    if rec_ids and sustainability_scores is not None else 0.0
                )

                precisions.append(precision_at_k(rec_ids, relevant, k))
                recalls.append(recall_at_k(rec_ids, relevant, k))
                f1s.append(f1_at_k(rec_ids, relevant, k))
                ndcgs.append(ndcg_at_k(rec_ids, relevant, k))
                hr.append(hit_rate_at_k(rec_ids, relevant, k))
                sus_scores.append(float(avg_sus))

            metrics_per_k[k] = {
                f"Precision@{k}": round(np.mean(precisions), 4),
                f"Recall@{k}": round(np.mean(recalls), 4),
                f"F1@{k}": round(np.mean(f1s), 4),
                f"NDCG@{k}": round(np.mean(ndcgs), 4),
                f"HitRate@{k}": round(np.mean(hr), 4),
                f"AvgSustainability@{k}": round(np.mean(sus_scores), 4),
            } if precisions else {}
        return metrics_per_k

    def evaluate_collaborative(self, cf_model, train_df: pd.DataFrame, test_df: pd.DataFrame) -> Dict:
        """Evaluate collaborative filtering recommender fitted on train_df."""
        test_df = test_df[test_df["rating"] >= 4.0]
        user_test = self._sample_users(test_df.groupby('user_id')['parent_asin'].apply(set).to_dict())
        user_train = train_df.groupby('user_id')['parent_asin'].apply(set).to_dict()

        metrics_per_k = {}
        for k in self.k_values:
            precisions, recalls, f1s, ndcgs, hr = [], [], [], [], []
            for user_id, test_items in user_test.items():
                train_items = user_train.get(user_id, set())
                relevant = self._expand_relevant_set(test_items, train_items, train_df, user_id)
                recs = cf_model.get_recommendations_for_user(user_id, top_k=k, exclude_ids=list(train_items))
                rec_ids = [r['product_id'] for r in recs]

                precisions.append(precision_at_k(rec_ids, relevant, k))
                recalls.append(recall_at_k(rec_ids, relevant, k))
                f1s.append(f1_at_k(rec_ids, relevant, k))
                ndcgs.append(ndcg_at_k(rec_ids, relevant, k))
                hr.append(hit_rate_at_k(rec_ids, relevant, k))

            metrics_per_k[k] = {
                f"Precision@{k}": round(np.mean(precisions), 4),
                f"Recall@{k}": round(np.mean(recalls), 4),
                f"F1@{k}": round(np.mean(f1s), 4),
                f"NDCG@{k}": round(np.mean(ndcgs), 4),
                f"HitRate@{k}": round(np.mean(hr), 4)
            }
        return metrics_per_k

    def evaluate_standard_hybrid(self, cb_model, cf_model, train_df: pd.DataFrame, test_df: pd.DataFrame, alpha: float = 0.5) -> Dict:
        """Evaluate standard hybrid recommender without EcoRank multi-objective re-ranking."""
        test_df = test_df[test_df["rating"] >= 4.0]
        user_test = self._sample_users(test_df.groupby('user_id')['parent_asin'].apply(set).to_dict())
        user_train = train_df.groupby('user_id')['parent_asin'].apply(set).to_dict()

        metrics_per_k = {}
        for k in self.k_values:
            precisions, recalls, f1s, ndcgs, hr, sus_scores = [], [], [], [], [], []
            for user_id, test_items in user_test.items():
                train_items = user_train.get(user_id, set())
                if not train_items:
                    continue
                relevant = self._expand_relevant_set(test_items, train_items, train_df, user_id)
                query_item = list(train_items)[0]
                cb_recs = {r['product_id']: r['content_score'] for r in cb_model.get_similar_products(query_item, top_k=100)}
                cf_recs = {r['product_id']: r['collaborative_score'] for r in cf_model.get_recommendations_for_user(user_id, top_k=100, exclude_ids=list(train_items))}

                all_ids = (set(cb_recs.keys()) | set(cf_recs.keys())) - train_items
                max_cb = max(cb_recs.values()) if cb_recs and max(cb_recs.values()) > 0 else 1.0

                scored = []
                for pid in all_ids:
                    s_cb = min(cb_recs.get(pid, 0.0) / max_cb, 1.0)
                    s_cf = min(cf_recs.get(pid, 0.0), 1.0)
                    h_score = alpha * s_cb + (1 - alpha) * s_cf
                    scored.append((pid, h_score))

                scored.sort(key=lambda x: x[1], reverse=True)
                rec_ids = [pid for pid, _ in scored[:k]]

                precisions.append(precision_at_k(rec_ids, relevant, k))
                recalls.append(recall_at_k(rec_ids, relevant, k))
                f1s.append(f1_at_k(rec_ids, relevant, k))
                ndcgs.append(ndcg_at_k(rec_ids, relevant, k))
                hr.append(hit_rate_at_k(rec_ids, relevant, k))
                if self.metadata_df is not None and "sustainability_score" in self.metadata_df:
                    scores = self.metadata_df.set_index("parent_asin")[
                        "sustainability_score"
                    ]
                    sus_scores.append(
                        float(scores.reindex(rec_ids).fillna(0).mean())
                        if rec_ids else 0.0
                    )

            metrics_per_k[k] = {
                f"Precision@{k}": round(np.mean(precisions), 4),
                f"Recall@{k}": round(np.mean(recalls), 4),
                f"F1@{k}": round(np.mean(f1s), 4),
                f"NDCG@{k}": round(np.mean(ndcgs), 4),
                f"HitRate@{k}": round(np.mean(hr), 4),
                f"AvgSustainability@{k}": (
                    round(float(np.mean(sus_scores)), 4) if sus_scores else 0.0
                )
            }
        return metrics_per_k

    def evaluate_ecorank_hybrid(self, hybrid_recommender, train_df: pd.DataFrame, test_df: pd.DataFrame) -> Dict:
        """Evaluate EcoRank multi-objective hybrid recommender."""
        test_df = test_df[test_df["rating"] >= 4.0]
        user_test = self._sample_users(test_df.groupby('user_id')['parent_asin'].apply(set).to_dict())
        user_train = train_df.groupby('user_id')['parent_asin'].apply(set).to_dict()

        metrics_per_k = {}
        for k in self.k_values:
            precisions, recalls, f1s, ndcgs, hr, sus_scores = [], [], [], [], [], []
            for user_id, test_items in user_test.items():
                train_items = list(user_train.get(user_id, set()))
                if not train_items:
                    continue
                relevant = self._expand_relevant_set(test_items, set(train_items), train_df, user_id)
                query_item = train_items[0]
                recs = hybrid_recommender.get_recommendations(
                    query_product_id=query_item,
                    user_id=user_id,
                    top_k=k
                )
                rec_ids = [r['product_id'] for r in recs]
                avg_sus = np.mean([r.get('sustainability_score', 0) for r in recs]) if recs else 0.0

                precisions.append(precision_at_k(rec_ids, relevant, k))
                recalls.append(recall_at_k(rec_ids, relevant, k))
                f1s.append(f1_at_k(rec_ids, relevant, k))
                ndcgs.append(ndcg_at_k(rec_ids, relevant, k))
                hr.append(hit_rate_at_k(rec_ids, relevant, k))
                sus_scores.append(avg_sus)

            metrics_per_k[k] = {
                f"Precision@{k}": round(np.mean(precisions), 4),
                f"Recall@{k}": round(np.mean(recalls), 4),
                f"F1@{k}": round(np.mean(f1s), 4),
                f"NDCG@{k}": round(np.mean(ndcgs), 4),
                f"HitRate@{k}": round(np.mean(hr), 4),
                f"AvgSustainability@{k}": (
                    round(float(np.mean(sus_scores)), 4) if sus_scores else 0.0
                )
            }
        return metrics_per_k

    def compile_results(
        self, popularity_metrics, cb_metrics,
        cf_metrics=None, std_hybrid_metrics=None, eco_metrics=None
    ) -> Dict:
        """Compile a comparison table of available models."""
        comparison = {}
        for k in self.k_values:
            pop_k = dict(popularity_metrics.get(k, {}))
            cb_k  = dict(cb_metrics.get(k, {})) if cb_metrics else {}
            cf_k  = dict(cf_metrics.get(k, {})) if cf_metrics else {}
            std_k = dict(std_hybrid_metrics.get(k, {})) if std_hybrid_metrics else {}
            eco_k = dict(eco_metrics.get(k, {})) if eco_metrics else {}

            pop_eco = pop_k.get(f"AvgSustainability@{k}", 0.0)
            ck_eco = cb_k.get(f"AvgSustainability@{k}", 0.0)
            eco_eco = eco_k.get(f"AvgSustainability@{k}", ck_eco)
            eco_gain_pct = (
                round(((eco_eco - pop_eco) / pop_eco) * 100, 2)
                if pop_eco > 0 else 0.0
            )

            pop_k[f"AvgEcoGain@{k}"] = 0.0
            cb_k[f"AvgEcoGain@{k}"] = (
                round(((ck_eco - pop_eco) / pop_eco) * 100, 2)
                if pop_eco > 0 and ck_eco else 0.0
            )
            if cf_k:
                cf_eco = cf_k.get(f"AvgSustainability@{k}", 0.0)
                cf_k[f"AvgEcoGain@{k}"] = (
                    round(((cf_eco - pop_eco) / pop_eco) * 100, 2)
                    if pop_eco > 0 else 0.0
                )
            if std_k:
                std_eco = std_k.get(f"AvgSustainability@{k}", 0.0)
                std_k[f"AvgEcoGain@{k}"] = (
                    round(((std_eco - pop_eco) / pop_eco) * 100, 2)
                    if pop_eco > 0 else 0.0
                )
            if eco_k:
                eco_k[f"AvgEcoGain@{k}"] = eco_gain_pct

            comparison[k] = {
                "Popularity Baseline": pop_k,
                "Content-Knowledge Hybrid (EcoRank)": cb_k,
            }
            if cf_k:
                comparison[k]["Collaborative Filtering"] = cf_k
            if std_k:
                comparison[k]["Standard Hybrid (α=0.5)"] = std_k
            if eco_k:
                comparison[k]["EcoRank Multi-Objective Hybrid"] = eco_k
        return comparison
