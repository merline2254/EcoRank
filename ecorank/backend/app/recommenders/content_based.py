"""
Content-Based Filtering using TF-IDF + Cosine Similarity
Based on product title, features, description, and category.
"""
import logging
import numpy as np
import pandas as pd
import joblib
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from scipy.sparse import save_npz, load_npz

logger = logging.getLogger(__name__)
MODELS_DIR = Path(__file__).resolve().parents[3] / "models"


class ContentBasedRecommender:
    """TF-IDF based content-based filtering."""

    def __init__(self):
        self.tfidf = None
        self.tfidf_matrix = None
        self.item_ids = []
        self.item_id_to_idx = {}
        self.metadata_df = None

    def fit(self, metadata_df: pd.DataFrame):
        """Train TF-IDF model on product content."""
        self.metadata_df = metadata_df.copy().reset_index(drop=True)
        self.item_ids = list(self.metadata_df['parent_asin'])
        self.item_id_to_idx = {asin: i for i, asin in enumerate(self.item_ids)}

        logger.info(f"Fitting TF-IDF on {len(self.item_ids)} products...")
        self.tfidf = TfidfVectorizer(
            max_features=5000,
            ngram_range=(1, 2),
            stop_words='english',
            min_df=1,
            sublinear_tf=True
        )
        corpus = self.metadata_df['content_text_clean'].fillna('').tolist()
        self.tfidf_matrix = self.tfidf.fit_transform(corpus)
        logger.info(f"TF-IDF matrix shape: {self.tfidf_matrix.shape}")

    def get_similar_products(self, product_id: str, top_k: int = 10, exclude_ids: list = None) -> list:
        """Return top-k similar products by cosine similarity."""
        if product_id not in self.item_id_to_idx:
            logger.warning(f"Product {product_id} not in index. Returning popular fallback.")
            return self._popularity_fallback(top_k)

        idx = self.item_id_to_idx[product_id]
        product_vec = self.tfidf_matrix[idx]
        cosine_scores = cosine_similarity(product_vec, self.tfidf_matrix).flatten()
        cosine_scores[idx] = 0  # Exclude the query product

        if exclude_ids:
            for eid in exclude_ids:
                if eid in self.item_id_to_idx:
                    cosine_scores[self.item_id_to_idx[eid]] = 0

        top_indices = np.argsort(cosine_scores)[::-1][:top_k]
        results = []
        for i in top_indices:
            results.append({
                "product_id": self.item_ids[i],
                "content_score": float(cosine_scores[i]),
                "rank": len(results) + 1
            })
        return results

    def get_similarity_score(self, product_id_a: str, product_id_b: str) -> float:
        """Get cosine similarity between two products."""
        if product_id_a not in self.item_id_to_idx or product_id_b not in self.item_id_to_idx:
            return 0.0
        idx_a = self.item_id_to_idx[product_id_a]
        idx_b = self.item_id_to_idx[product_id_b]
        sim = cosine_similarity(self.tfidf_matrix[idx_a], self.tfidf_matrix[idx_b])
        return float(sim[0][0])

    def _popularity_fallback(self, top_k: int) -> list:
        """Fallback: return top-rated products."""
        if self.metadata_df is not None:
            top = self.metadata_df.nlargest(top_k, 'average_rating')
            return [
                {"product_id": row['parent_asin'], "content_score": 0.5, "rank": rank + 1}
                for rank, (_, row) in enumerate(top.iterrows())
            ]
        return []

    def save(self):
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.tfidf, MODELS_DIR / "tfidf_vectorizer.pkl")
        save_npz(str(MODELS_DIR / "tfidf_matrix.npz"), self.tfidf_matrix)
        import json
        with open(MODELS_DIR / "cb_item_ids.json", 'w') as f:
            json.dump(self.item_ids, f)
        self.metadata_df.to_parquet(MODELS_DIR / "cb_metadata.parquet", index=False)
        logger.info("Content-based model saved.")

    def load(self):
        self.tfidf = joblib.load(MODELS_DIR / "tfidf_vectorizer.pkl")
        self.tfidf_matrix = load_npz(str(MODELS_DIR / "tfidf_matrix.npz"))
        import json
        with open(MODELS_DIR / "cb_item_ids.json", 'r') as f:
            self.item_ids = json.load(f)
        self.item_id_to_idx = {asin: i for i, asin in enumerate(self.item_ids)}
        self.metadata_df = pd.read_parquet(MODELS_DIR / "cb_metadata.parquet")
        logger.info("Content-based model loaded.")
        return self

    def is_trained(self) -> bool:
        return self.tfidf is not None and self.tfidf_matrix is not None
