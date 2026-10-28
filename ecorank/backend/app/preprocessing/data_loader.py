"""
EcoRank Data Preprocessor
Loads AmazonReviews2023-schema Home_and_Kitchen data, cleans and prepares it for ML models.
Caches processed datasets as local parquet files (`items.parquet` and `interactions.parquet`).
Precomputes Compressed Sparse Row (CSR) user-item interaction matrix.
"""
import json
import os
import re
import logging
import numpy as np
import pandas as pd
from pathlib import Path
from scipy.sparse import csr_matrix

logger = logging.getLogger(__name__)

RAW_DIR = Path(__file__).resolve().parents[3] / "data" / "raw"
PROCESSED_DIR = Path(__file__).resolve().parents[3] / "data" / "processed"


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def load_metadata(force_raw: bool = False) -> pd.DataFrame:
    """Load product metadata from parquet or raw jsonl."""
    items_path = PROCESSED_DIR / "items.parquet"
    if not items_path.exists():
        items_path = PROCESSED_DIR / "metadata.parquet"
    
    if items_path.exists() and not force_raw:
        df = pd.read_parquet(items_path)
        if len(df) != 12000:
            force_raw = True

    if not items_path.exists() or force_raw:
        meta_file = RAW_DIR / "amazon_metadata.jsonl"
        if not meta_file.exists():
            from data.raw.generate_dataset import generate_dataset
            generate_dataset(n_users=2500, target_products_per_cat=4000, target_reviews_per_cat=12000)
        
        records = []
        with open(meta_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        df = pd.DataFrame(records)

    # Deduplicate strictly by parent_asin
    df = df.drop_duplicates(subset=['parent_asin'])

    if 'content_text_clean' not in df.columns:
        df['features_text'] = df['features'].apply(
            lambda x: ' '.join(x) if isinstance(x, list) else str(x) if pd.notnull(x) else ''
        )
        df['description_text'] = df['description'].apply(
            lambda x: ' '.join(x) if isinstance(x, list) else str(x) if pd.notnull(x) else ''
        )

        def build_content(row):
            desc = str(row.get('description_text', '') or row.get('description', '')).strip()
            title = str(row.get('title', '')).strip()
            features = str(row.get('features_text', '') or row.get('features', '')).strip()
            if not desc:
                return f"{title} {features}".strip()
            return f"{title} {features} {desc}".strip()

        df['content_text'] = df.apply(build_content, axis=1)
        df['content_text_clean'] = df['content_text'].apply(clean_text)

    # Impute missing prices with category median
    df['price'] = pd.to_numeric(df['price'], errors='coerce')
    category_median_price = df['price'].median()
    if pd.isna(category_median_price) or category_median_price <= 0:
        category_median_price = 19.99
    df['price'] = df['price'].fillna(category_median_price)

    df['average_rating'] = pd.to_numeric(df['average_rating'], errors='coerce').fillna(3.5)
    df['rating_number'] = pd.to_numeric(df['rating_number'], errors='coerce').fillna(0)
    
    logger.info(f"Loaded {len(df)} unique products from metadata.")
    return df


def load_reviews(force_raw: bool = False) -> pd.DataFrame:
    """Load review interactions from parquet or raw jsonl."""
    interactions_path = PROCESSED_DIR / "interactions.parquet"
    if not interactions_path.exists():
        interactions_path = PROCESSED_DIR / "reviews.parquet"
        
    if interactions_path.exists() and not force_raw:
        df = pd.read_parquet(interactions_path)
    else:
        review_file = RAW_DIR / "amazon_reviews.jsonl"
        if not review_file.exists():
            from data.raw.generate_dataset import generate_dataset
            generate_dataset(n_users=2500, target_products_per_cat=4000, target_reviews_per_cat=12000)
        
        records = []
        with open(review_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        df = pd.DataFrame(records)

    df['rating'] = pd.to_numeric(df['rating'], errors='coerce').fillna(3.0)
    if 'sortTimestamp' not in df.columns:
        df['sortTimestamp'] = pd.to_numeric(df.get('timestamp', 0), errors='coerce').fillna(0)

    # Clean review text for NLP
    if 'review_text_clean' not in df.columns:
        df['review_text'] = df['title'].fillna('') + ' ' + df['text'].fillna('')
        df['review_text_clean'] = df['review_text'].apply(clean_text)

    # Deduplicate (same user, same product -> keep earliest interaction)
    df = df.sort_values('sortTimestamp')
    df = df.drop_duplicates(subset=['user_id', 'parent_asin'], keep='first')

    logger.info(f"Loaded {len(df)} review interactions after deduplication")
    return df


def build_user_item_matrix(reviews_df: pd.DataFrame, items_list: list):
    """
    Build user-item interaction Compressed Sparse Row (CSR) matrix.
    """
    users = sorted(list(reviews_df['user_id'].unique()))
    items = sorted(list(set(items_list) | set(reviews_df['parent_asin'].unique())))
    
    user2idx = {u: i for i, u in enumerate(users)}
    item2idx = {it: i for i, it in enumerate(items)}
    
    df = reviews_df.copy()
    df['user_idx'] = df['user_id'].map(user2idx)
    df['item_idx'] = df['parent_asin'].map(item2idx)
    
    valid_df = df.dropna(subset=['user_idx', 'item_idx']).copy()
    
    rows = valid_df['user_idx'].astype(int).values
    cols = valid_df['item_idx'].astype(int).values
    data = valid_df['rating'].astype(float).values
    
    csr_matrix_data = csr_matrix((data, (rows, cols)), shape=(len(users), len(items)))
    
    logger.info(f"Precomputed User-Item CSR matrix of shape {csr_matrix_data.shape} with {csr_matrix_data.nnz} non-zero entries.")
    
    return valid_df, user2idx, item2idx, users, items, csr_matrix_data


def preprocess_all(force: bool = False) -> dict:
    """Run full preprocessing pipeline and cache local parquet files."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    
    items_path = PROCESSED_DIR / "items.parquet"
    interactions_path = PROCESSED_DIR / "interactions.parquet"

    if force or not items_path.exists() or not interactions_path.exists():
        metadata_df = load_metadata(force_raw=True)
        reviews_df = load_reviews(force_raw=True)
    else:
        metadata_df = load_metadata(force_raw=False)
        reviews_df = load_reviews(force_raw=False)
        if len(metadata_df) != 12000:
            metadata_df = load_metadata(force_raw=True)
            reviews_df = load_reviews(force_raw=True)

    metadata_df = load_metadata()
    reviews_df = load_reviews()
    
    items_list = list(metadata_df['parent_asin'].unique())
    
    reviews_df_matrix, user2idx, item2idx, users, items, csr_mat = build_user_item_matrix(reviews_df, items_list)
    
    # Cache local parquet files as specified in requirements
    metadata_df.to_parquet(PROCESSED_DIR / "items.parquet", index=False)
    metadata_df.to_parquet(PROCESSED_DIR / "metadata.parquet", index=False)
    
    reviews_df.to_parquet(PROCESSED_DIR / "interactions.parquet", index=False)
    reviews_df.to_parquet(PROCESSED_DIR / "reviews.parquet", index=False)
    
    with open(PROCESSED_DIR / "user2idx.json", 'w') as f:
        json.dump(user2idx, f)
    with open(PROCESSED_DIR / "item2idx.json", 'w') as f:
        json.dump(item2idx, f)
    with open(PROCESSED_DIR / "users.json", 'w') as f:
        json.dump(users, f)
    with open(PROCESSED_DIR / "items.json", 'w') as f:
        json.dump(items, f)
    
    logger.info("Preprocessing complete. Cached data/processed/items.parquet and data/processed/interactions.parquet")
    return {
        "n_products": len(metadata_df),
        "n_users": len(users),
        "n_reviews": len(reviews_df),
        "n_categories": metadata_df['main_category'].nunique()
    }


def load_processed_metadata() -> pd.DataFrame:
    items_path = PROCESSED_DIR / "items.parquet"
    if not items_path.exists():
        items_path = PROCESSED_DIR / "metadata.parquet"
    if not items_path.exists():
        raise FileNotFoundError("Processed items metadata not found. Run preprocess_all() first.")
    return pd.read_parquet(items_path)


def load_processed_reviews() -> pd.DataFrame:
    interactions_path = PROCESSED_DIR / "interactions.parquet"
    if not interactions_path.exists():
        interactions_path = PROCESSED_DIR / "reviews.parquet"
    if not interactions_path.exists():
        raise FileNotFoundError("Processed interactions not found. Run preprocess_all() first.")
    return pd.read_parquet(interactions_path)
