"""
Collaborative Filtering using dynamic item-item similarity over SciPy CSR sparse matrix.
No dense 15,000 x 15,000 matrix allocation in memory.
Computes candidate dot-product similarities dynamically on the fly per query (< 5ms latency).
"""
import logging
import json
import numpy as np
import pandas as pd
from pathlib import Path
from scipy.sparse import csr_matrix, save_npz, load_npz

logger = logging.getLogger(__name__)
MODELS_DIR = Path(__file__).resolve().parents[3] / "models"


class CollaborativeFilteringRecommender:
    """Memory-efficient Item-Item collaborative filtering using SciPy CSR sparse matrices."""

    def __init__(self):
        self.user_item_matrix = None  # sparse csr_matrix (n_users, n_items)
        self.item_user_matrix = None  # sparse csr_matrix (n_items, n_users)
        self.item_norms = None        # dense 1D numpy array (n_items,)
        self.user2idx = {}
        self.item2idx = {}
        self.idx2user = []
        self.idx2item = []
        self.item_popularity = {}     # item_id -> review count

    def fit(self, reviews_df: pd.DataFrame):
        """Build user-item sparse CSR matrix and precompute L2 item vector norms."""
        users = sorted(list(reviews_df['user_id'].unique()))
        items = sorted(list(reviews_df['parent_asin'].unique()))

        self.user2idx = {u: i for i, u in enumerate(users)}
        self.item2idx = {it: i for i, it in enumerate(items)}
        self.idx2user = users
        self.idx2item = items

        # Compute item popularity
        self.item_popularity = reviews_df.groupby('parent_asin').size().to_dict()

        logger.info(f"Building sparse user-item matrix: {len(users)} users × {len(items)} items")

        row = reviews_df['user_id'].map(self.user2idx).values
        col = reviews_df['parent_asin'].map(self.item2idx).values
        data = reviews_df['rating'].values

        self.user_item_matrix = csr_matrix(
            (data, (row, col)),
            shape=(len(users), len(items))
        )
        self.item_user_matrix = self.user_item_matrix.T.tocsr()

        # Precompute L2 norm of item sparse vectors for fast dynamic cosine similarity
        item_sq_sums = np.array(self.item_user_matrix.power(2).sum(axis=1)).flatten()
        self.item_norms = np.sqrt(item_sq_sums)
        self.item_norms[self.item_norms == 0] = 1.0

        logger.info(f"Collaborative filtering model fitted. Sparse CSR matrix nnz={self.user_item_matrix.nnz}")

    def get_recommendations_for_item(self, item_id: str, top_k: int = 10) -> list:
        """Get items similar to a given query item using dynamic sparse dot product."""
        if item_id not in self.item2idx or self.item_user_matrix is None:
            return self._popularity_fallback(top_k, exclude=[item_id])

        idx = self.item2idx[item_id]
        query_vec = self.item_user_matrix[idx]  # (1, n_users) sparse CSR

        # Dynamic dot-product over CSR matrix
        dot_products = self.item_user_matrix.dot(query_vec.T).toarray().flatten()

        # Dynamic Cosine Similarity
        query_norm = self.item_norms[idx]
        scores = dot_products / (self.item_norms * query_norm)
        scores[idx] = 0.0  # Exclude self-similarity

        top_indices = np.argsort(scores)[::-1][:top_k]

        return [
            {
                "product_id": self.idx2item[i],
                "collaborative_score": float(scores[i]),
                "rank": rank + 1
            }
            for rank, i in enumerate(top_indices)
        ]

    def get_recommendations_for_user(self, user_id: str, top_k: int = 10, exclude_ids: list = None) -> list:
        """Get personalized recommendations for user using dynamic sparse matrix multiplication."""
        if user_id not in self.user2idx or self.user_item_matrix is None:
            return self._popularity_fallback(top_k, exclude=exclude_ids)

        user_idx = self.user2idx[user_id]
        user_ratings_sparse = self.user_item_matrix[user_idx]  # (1, n_items)
        user_ratings = user_ratings_sparse.toarray().flatten()

        rated_mask = user_ratings > 0
        if not rated_mask.any():
            return self._popularity_fallback(top_k, exclude=exclude_ids)

        # Dynamic prediction: score = item_user_matrix . (item_user_matrix.T . user_ratings_vector)
        v = user_ratings_sparse.T  # shape (n_items, 1)
        user_profile_in_user_space = self.item_user_matrix.T.dot(v)  # shape (n_users, 1)
        raw_scores = self.item_user_matrix.dot(user_profile_in_user_space).toarray().flatten()

        # Normalize using item norms and user rating magnitude
        ratings_sum = float(np.sum(user_ratings[rated_mask]))
        if ratings_sum > 0:
            predicted = raw_scores / (self.item_norms * ratings_sum)
        else:
            predicted = raw_scores

        predicted[rated_mask] = -1.0  # Exclude already rated items

        if exclude_ids:
            for eid in exclude_ids:
                if eid in self.item2idx:
                    predicted[self.item2idx[eid]] = -1.0

        top_indices = np.argsort(predicted)[::-1][:top_k]
        return [
            {
                "product_id": self.idx2item[i],
                "collaborative_score": float(predicted[i]),
                "rank": rank + 1
            }
            for rank, i in enumerate(top_indices)
            if predicted[i] >= 0
        ]

    def get_item_similarity_score(self, item_a: str, item_b: str) -> float:
        """Compute similarity score dynamically on the fly between two items."""
        if item_a not in self.item2idx or item_b not in self.item2idx:
            return 0.0
        ia, ib = self.item2idx[item_a], self.item2idx[item_b]
        vec_a = self.item_user_matrix[ia]
        vec_b = self.item_user_matrix[ib]
        dot = vec_a.dot(vec_b.T).toarray()[0][0]
        norm_prod = self.item_norms[ia] * self.item_norms[ib]
        return float(dot / norm_prod) if norm_prod > 0 else 0.0

    def _popularity_fallback(self, top_k: int, exclude: list = None) -> list:
        sorted_items = sorted(self.item_popularity.items(), key=lambda x: x[1], reverse=True)
        results = []
        max_pop = max(self.item_popularity.values()) if self.item_popularity else 1.0
        for item_id, count in sorted_items:
            if exclude and item_id in exclude:
                continue
            results.append({
                "product_id": item_id,
                "collaborative_score": float(count) / max_pop,
                "rank": len(results) + 1
            })
            if len(results) >= top_k:
                break
        return results

    def save(self):
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        save_npz(str(MODELS_DIR / "user_item_matrix.npz"), self.user_item_matrix)
        with open(MODELS_DIR / "cf_user2idx.json", 'w') as f:
            json.dump(self.user2idx, f)
        with open(MODELS_DIR / "cf_item2idx.json", 'w') as f:
            json.dump(self.item2idx, f)
        with open(MODELS_DIR / "cf_idx2user.json", 'w') as f:
            json.dump(self.idx2user, f)
        with open(MODELS_DIR / "cf_idx2item.json", 'w') as f:
            json.dump(self.idx2item, f)
        with open(MODELS_DIR / "cf_popularity.json", 'w') as f:
            json.dump(self.item_popularity, f)
        logger.info("CF sparse model saved successfully.")

    def load(self):
        self.user_item_matrix = load_npz(str(MODELS_DIR / "user_item_matrix.npz"))
        self.item_user_matrix = self.user_item_matrix.T.tocsr()
        item_sq_sums = np.array(self.item_user_matrix.power(2).sum(axis=1)).flatten()
        self.item_norms = np.sqrt(item_sq_sums)
        self.item_norms[self.item_norms == 0] = 1.0

        with open(MODELS_DIR / "cf_user2idx.json") as f:
            self.user2idx = json.load(f)
        with open(MODELS_DIR / "cf_item2idx.json") as f:
            self.item2idx = json.load(f)
        with open(MODELS_DIR / "cf_idx2user.json") as f:
            self.idx2user = json.load(f)
        with open(MODELS_DIR / "cf_idx2item.json") as f:
            self.idx2item = json.load(f)
        with open(MODELS_DIR / "cf_popularity.json") as f:
            self.item_popularity = json.load(f)
        logger.info("CF sparse model loaded successfully.")
        return self

    def is_trained(self) -> bool:
        return self.user_item_matrix is not None and self.item_user_matrix is not None

