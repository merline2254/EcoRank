"""Train EcoRank on authentic Amazon Reviews 2023 data by default."""
import argparse
import json
import os
import sys
import logging
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent
PROCESSED_DIR = Path(os.getenv("PROCESSED_DIR", PROJECT_DIR / "data" / "processed"))
REAL_DATA_DIR = PROCESSED_DIR / "amazon2023_real"
MODELS_DIR = Path(os.getenv("MODELS_DIR", PROJECT_DIR / "models"))

sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_DIR))

from app.recommenders.cascaded_hybrid import (
    CATALOG_MEAN_RATING,
    ContentKnowledgeRecommender,
)
from app.sustainability.scorer import SustainabilityScorer
from app.evaluation.metrics import ModelEvaluator


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Train EcoRank recommendation models.")
    parser.add_argument(
        "--dataset",
        choices=("amazon2023", "synthetic"),
        default="amazon2023",
        help="Training data source. Authentic Amazon Reviews 2023 is the default.",
    )
    parser.add_argument(
        "--products-per-category", type=int, default=4000,
        help="Amazon products to ingest per category (4,000 x 3 categories = 12,000 by default).",
    )
    parser.add_argument(
        "--reviews-per-category", type=int, default=10000,
        help="Amazon reviews to ingest per category when the real-data cache is absent.",
    )
    parser.add_argument(
        "--refresh-data", action="store_true",
        help="Re-download the selected Amazon Reviews 2023 sample.",
    )
    return parser.parse_args(argv)


def load_training_data(args):
    if args.dataset == "amazon2023":
        from data.raw.ingest_amazon2023 import CATEGORIES, ingest_real_amazon_data
        metadata_path = REAL_DATA_DIR / "metadata.parquet"
        reviews_path = REAL_DATA_DIR / "reviews.parquet"
        expected_products = args.products_per_category * len(CATEGORIES)
        cached_products = (
            pd.read_parquet(metadata_path, columns=["parent_asin"]).shape[0]
            if metadata_path.exists()
            else 0
        )
        if (
            args.refresh_data
            or not metadata_path.exists()
            or not reviews_path.exists()
            or cached_products != expected_products
        ):
            ingest_real_amazon_data(
                target_products_per_category=args.products_per_category,
                target_reviews_per_category=args.reviews_per_category,
            )
        metadata_df = pd.read_parquet(metadata_path)
        reviews_df = pd.read_parquet(reviews_path)
        actual_per_category = metadata_df["main_category"].value_counts()
        missing_categories = [
            category for category, _ in CATEGORIES
            if actual_per_category.get(category, 0) != args.products_per_category
        ]
        if len(metadata_df) != expected_products or missing_categories:
            raise ValueError(
                f"Expected {expected_products} Amazon products "
                f"({args.products_per_category} per category), got {len(metadata_df)}; "
                f"categories with incomplete counts: {missing_categories}."
            )
        source = "Amazon Reviews 2023 (McAuley-Lab/Amazon-Reviews-2023)"
    else:
        from app.preprocessing.data_loader import load_metadata, load_reviews
        metadata_df = load_metadata(force_raw=True)
        reviews_df = load_reviews(force_raw=True)
        source = "Synthetic AmazonReviews2023-style demo data"

    required_metadata = {"parent_asin", "title", "features", "description"}
    required_reviews = {"user_id", "parent_asin", "rating", "sortTimestamp"}
    missing_metadata = required_metadata - set(metadata_df.columns)
    missing_reviews = required_reviews - set(reviews_df.columns)
    if missing_metadata or missing_reviews:
        raise ValueError(
            f"Training data is missing columns: metadata={sorted(missing_metadata)}, "
            f"reviews={sorted(missing_reviews)}"
        )

    metadata_df = metadata_df.drop_duplicates("parent_asin").copy()
    reviews_df["rating"] = pd.to_numeric(
        reviews_df["rating"], errors="coerce"
    )
    reviews_df = reviews_df[reviews_df["rating"].between(1.0, 5.0)]
    reviews_df["sortTimestamp"] = pd.to_numeric(
        reviews_df["sortTimestamp"], errors="coerce"
    ).fillna(0)
    reviews_df = reviews_df.dropna(subset=["user_id", "parent_asin", "rating"])
    reviews_df = reviews_df[
        reviews_df["parent_asin"].isin(metadata_df["parent_asin"])
    ]
    reviews_df = reviews_df.sort_values("sortTimestamp", kind="stable").drop_duplicates(
        subset=["user_id", "parent_asin"], keep="first"
    )
    if metadata_df.empty or reviews_df.empty:
        raise ValueError(
            "Training requires non-empty product metadata and reviews with matching "
            "product IDs. No compatible interactions were found."
        )
    logger.info(
        "Verified matching dataset: %s products, %s reviews, %s users, %s products "
        "with interactions.",
        len(metadata_df),
        len(reviews_df),
        reviews_df["user_id"].nunique(),
        reviews_df["parent_asin"].nunique(),
    )
    return metadata_df, reviews_df, source


def main(argv=None):
    args = parse_args(argv)
    if args.products_per_category < 1 or args.reviews_per_category < 1:
        raise ValueError("Per-category Amazon ingestion limits must be positive.")

    logger.info("=" * 60)
    logger.info("EcoRank Training – Cascaded Content-Knowledge Hybrid")
    logger.info("=" * 60)

    logger.info("\n[1/4] Loading %s data…", args.dataset)
    metadata_df, reviews_df, dataset_source = load_training_data(args)
    stats = {
        "n_products": int(len(metadata_df)),
        "n_users": int(reviews_df["user_id"].nunique()),
        "n_reviews": int(len(reviews_df)),
        "n_categories": int(metadata_df["main_category"].nunique()),
        "n_products_with_reviews": int(reviews_df["parent_asin"].nunique()),
        "products_per_category": {
            str(category): int(count)
            for category, count in metadata_df["main_category"].value_counts().items()
        },
        "reviews_per_category": {
            str(category): int(count)
            for category, count in reviews_df["category"].value_counts().items()
        } if "category" in reviews_df else {},
    }

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    metadata_df.to_parquet(PROCESSED_DIR / "metadata.parquet", index=False)
    metadata_df.to_parquet(PROCESSED_DIR / "items.parquet", index=False)
    reviews_df.to_parquet(PROCESSED_DIR / "reviews.parquet", index=False)
    reviews_df.to_parquet(PROCESSED_DIR / "interactions.parquet", index=False)

    # ── Step 2: Compute sustainability proxy scores ───────────────────
    logger.info("\n[2/4] Computing EcoRank Sustainability Proxy Scores…")
    sus_scorer = SustainabilityScorer()
    metadata_df = sus_scorer.fit(metadata_df)
    sus_scorer.save()

    metadata_df.to_parquet(PROCESSED_DIR / "metadata_scored.parquet", index=False)
    logger.info(f"Sustainability score distribution: {sus_scorer.get_distribution()}")

    # ── Step 3: Split interactions and evaluate without held-out rating leakage ──
    logger.info("\n[3/4] Creating chronological train/test split…")
    evaluator = ModelEvaluator(k_values=[5, 10], metadata_df=metadata_df)
    train_df, test_df = evaluator.create_leaveone_splits(reviews_df)

    evaluation_metadata = metadata_df.copy()
    training_rating_stats = train_df.groupby("parent_asin")["rating"].agg(
        ["mean", "count"]
    )
    evaluation_metadata["average_rating"] = (
        evaluation_metadata["parent_asin"]
        .map(training_rating_stats["mean"])
        .fillna(CATALOG_MEAN_RATING)
    )
    evaluation_metadata["rating_number"] = (
        evaluation_metadata["parent_asin"]
        .map(training_rating_stats["count"])
        .fillna(0)
        .astype(int)
    )
    evaluation_model = ContentKnowledgeRecommender().fit(evaluation_metadata)

    # ── Step 4: Train deployment model, then evaluate ─────────────────
    logger.info("\n[4/4] Training deployment recommender and evaluating…")
    ck = ContentKnowledgeRecommender().fit(metadata_df)
    ck.save()
    logger.info("ContentKnowledgeRecommender saved.")

    pop_metrics = evaluator.evaluate_popularity_baseline(train_df, test_df)
    cb_metrics = evaluator.evaluate_content_based_ck(
        evaluation_model, train_df, test_df
    )

    comparison = evaluator.compile_results(
        pop_metrics, cb_metrics, None, None, None
    )

    MODELS_DIR.mkdir(exist_ok=True)
    with open(MODELS_DIR / "evaluation_results.json", "w", encoding="utf-8") as f:
        json.dump(comparison, f, indent=2)
    logger.info("Evaluation results saved.")

    positive_test_users = int(
        test_df.loc[test_df["rating"] >= 4.0, "user_id"].nunique()
    )
    manifest = {
        "dataset_source": dataset_source,
        "dataset_id": (
            "McAuley-Lab/Amazon-Reviews-2023"
            if args.dataset == "amazon2023" else "synthetic-demo"
        ),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": stats,
        "training_reviews": int(len(train_df)),
        "held_out_reviews": int(len(test_df)),
        "positive_users_evaluated": min(positive_test_users, 200),
        "split_strategy": "Per-user chronological leave-last-out; relevant rating >= 4",
        "evaluation_k": [5, 10],
        "evaluation_note": (
            "Content-based relevance uses a text profile of the user's training "
            "history, excludes seen items, and evaluates only held-out ratings >= 4."
            " Bayesian rating inputs are recomputed from the training split."
        ),
        "sustainability_note": (
            "Sustainability values are keyword-derived proxy scores, not "
            "environmental certifications or measured lifecycle impacts."
        ),
    }
    with open(MODELS_DIR / "training_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    logger.info("Training manifest saved.")

    logger.info("\n" + "=" * 60)
    logger.info("Training complete! All models saved to /models/")
    for k, v in stats.items():
        logger.info(f"  {k}: {v}")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
