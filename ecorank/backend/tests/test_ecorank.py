"""
Unit and Integration Test Suite for EcoRank Backend
"""
import sys
from pathlib import Path
import pytest
import pandas as pd
import numpy as np
from fastapi.testclient import TestClient

# Ensure app is in python path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.sustainability.scorer import SustainabilityScorer
from app.optimization.ecorank_optimizer import EcoRankOptimizer, OptimizationWeights
from app.recommenders.content_based import ContentBasedRecommender
from app.recommenders.collaborative import CollaborativeFilteringRecommender
from app.recommenders.cascaded_hybrid import ContentKnowledgeRecommender
from app.api.recommendations import to_product_contract
from app.evaluation.metrics import ModelEvaluator
from app.services.hybrid_recommender import HybridRecommender
from app.services.model_manager import model_manager
from app.main import app
from app.recommender import get_canonical_title


@pytest.fixture(scope="module")
def sample_metadata():
    return pd.DataFrame([
        {
            'parent_asin': 'PROD_001',
            'title': 'Organic Bamboo Water Bottle',
            'main_category': 'Home & Kitchen',
            'price': 25.0,
            'average_rating': 4.8,
            'rating_number': 120,
            'features': ['100% organic bamboo', 'BPA free', 'plastic-free packaging'],
            'description': ['Reusable eco water bottle made from recycled materials.'],
            'content_text_clean': 'organic bamboo water bottle bpa free plastic-free recycled'
        },
        {
            'parent_asin': 'PROD_002',
            'title': 'Plastic Water Bottle',
            'main_category': 'Home & Kitchen',
            'price': 10.0,
            'average_rating': 3.5,
            'rating_number': 50,
            'features': ['Standard plastic bottle'],
            'description': ['Basic synthetic water bottle.'],
            'content_text_clean': 'plastic water bottle standard synthetic'
        },
        {
            'parent_asin': 'PROD_003',
            'title': 'Recycled Stainless Steel Thermos',
            'main_category': 'Home & Kitchen',
            'price': 30.0,
            'average_rating': 4.9,
            'rating_number': 200,
            'features': ['Made with 90% recycled steel', 'Vacuum insulated'],
            'description': ['Thermal insulated bottle.'],
            'content_text_clean': 'recycled stainless steel thermos thermal insulated bottle'
        }
    ])


@pytest.fixture(scope="module")
def sample_reviews():
    return pd.DataFrame([
        {'user_id': 'U1', 'parent_asin': 'PROD_001', 'rating': 5.0},
        {'user_id': 'U1', 'parent_asin': 'PROD_003', 'rating': 4.0},
        {'user_id': 'U2', 'parent_asin': 'PROD_001', 'rating': 4.0},
        {'user_id': 'U2', 'parent_asin': 'PROD_002', 'rating': 2.0},
        {'user_id': 'U3', 'parent_asin': 'PROD_002', 'rating': 3.0},
        {'user_id': 'U3', 'parent_asin': 'PROD_003', 'rating': 5.0},
    ])


def test_canonical_title_deduplicates_pack_sizes():
    assert get_canonical_title('Reusable Bottle 4-Pack') == get_canonical_title('Reusable Bottle 6-pack')
    assert get_canonical_title('Reusable Bottle (Pack of 4)') == get_canonical_title('Reusable Bottle Pack of 6')


def test_sustainability_scorer(sample_metadata):
    scorer = SustainabilityScorer()
    df_scored = scorer.fit(sample_metadata)
    
    score1 = scorer.get_score('PROD_001')['total_score']
    score2 = scorer.get_score('PROD_002')['total_score']
    
    assert score1 > score2, "Eco product PROD_001 should have a higher score than plastic PROD_002"
    assert scorer.get_score('NON_EXISTENT')['total_score'] == 0.0


def test_optimization_weights():
    w = OptimizationWeights(relevance=2.0, sustainability=2.0, rating=0.0, preference_match=0.0, value=0.0)
    w_norm = w.normalize()
    assert abs(w_norm.relevance - 0.5) < 1e-5
    assert abs(w_norm.sustainability - 0.5) < 1e-5


def test_ecorank_optimizer(sample_metadata):
    optimizer = EcoRankOptimizer()
    candidates = [
        {
            'product_id': 'PROD_001',
            'content_score': 0.9,
            'collaborative_score': 0.8,
            'sustainability_score': 0.85,
            'average_rating': 4.8,
            'price': 25.0,
            'preference_score': 0.8
        },
        {
            'product_id': 'PROD_002',
            'content_score': 0.7,
            'collaborative_score': 0.3,
            'sustainability_score': 0.1,
            'average_rating': 3.5,
            'price': 10.0,
            'preference_score': 0.2
        }
    ]
    scores = optimizer.compute_ecorank_scores(candidates)
    assert len(scores) == 2
    assert scores[0]['product_id'] == 'PROD_001'
    assert scores[0]['ecorank_score'] > scores[1]['ecorank_score']


def test_content_based_recommender(sample_metadata):
    cb = ContentBasedRecommender()
    cb.fit(sample_metadata)
    recs = cb.get_similar_products('PROD_001', top_k=2)
    assert len(recs) > 0
    assert recs[0]['product_id'] != 'PROD_001'


def test_content_knowledge_search_prioritizes_title_relevance(sample_metadata):
    recommender = ContentKnowledgeRecommender().fit(sample_metadata)

    results = recommender.recommend(
        query="stainless steel thermos",
        top_k=2,
        weights_override={"w_rel": 1.0, "w_eco": 0.0, "w_val": 0.0, "w_rat": 0.0},
    )

    assert results
    assert results[0]["product_id"] == "PROD_003"
    assert results[0]["rel_score"] > 0.5


def test_content_knowledge_search_excludes_seen_products(sample_metadata):
    recommender = ContentKnowledgeRecommender().fit(sample_metadata)

    results = recommender.recommend(
        query="water bottle",
        top_k=3,
        exclude_ids=["PROD_001", "PROD_002"],
    )

    assert all(item["product_id"] not in {"PROD_001", "PROD_002"} for item in results)


def test_content_knowledge_custom_weights_are_validated(sample_metadata):
    recommender = ContentKnowledgeRecommender().fit(sample_metadata)

    with pytest.raises(ValueError, match="At least one custom weight"):
        recommender.recommend(
            query="water bottle",
            weights_override={
                "w_rel": 0.0,
                "w_eco": 0.0,
                "w_val": 0.0,
                "w_rat": 0.0,
            },
        )


def test_search_rejects_unrelated_cross_category_partial_phrase_match():
    catalog = pd.DataFrame([
        {
            "parent_asin": "WATER_001",
            "title": "Reusable Stainless Steel Water Bottle",
            "category": "Home & Kitchen",
            "main_category": "Home_and_Kitchen",
            "features": "Reusable insulated bottle",
            "description": "Water bottle for daily hydration.",
            "price": 20.0,
            "average_rating": 4.5,
            "rating_number": 100,
        },
        {
            "parent_asin": "NAIL_001",
            "title": "Water-Based Nail Polish Bottle Set",
            "category": "Beauty & Personal Care",
            "main_category": "Beauty_and_Personal_Care",
            "features": "Glass nail polish bottles",
            "description": "Water bottle shaped nail polish bottle with a reusable cap.",
            "price": 15.0,
            "average_rating": 5.0,
            "rating_number": 1000,
        },
    ])
    recommender = ContentKnowledgeRecommender().fit(catalog)

    results = recommender.recommend(
        query="water bottle",
        top_k=10,
        weights_override={
            "w_rel": 0.25,
            "w_eco": 0.65,
            "w_val": 0.05,
            "w_rat": 0.05,
        },
    )

    assert results
    assert results[0]["product_id"] == "WATER_001"
    assert all(result["product_id"] != "NAIL_001" for result in results)
    assert all(result["rel_score"] >= 0.25 for result in results)


def test_search_returns_no_candidates_below_relevance_cutoff(sample_metadata):
    recommender = ContentKnowledgeRecommender().fit(sample_metadata)

    assert recommender.recommend("unmatched query words", top_k=10) == []


def test_search_uses_fixed_relevance_eco_score_and_preserves_product_contract():
    materials = [
        "Stainless Steel",
        "Borosilicate Glass",
        "Moso Bamboo",
        "Organic Cotton",
        "Jute",
        "Food Grade Silicone",
        "Polypropylene",
        "Tupperware",
        "PET Plastic",
        "Virgin Polyethylene",
        "Polystyrene",
    ]
    catalog = pd.DataFrame([
        {
            "parent_asin": f"BOTTLE_{index:02}",
            "title": f"{material} Water Bottle",
            "category": "Home & Kitchen",
            "main_category": "Home_and_Kitchen",
            "features": "",
            "description": "",
            "price": 20.0,
            "average_rating": 4.0,
            "rating_number": 10,
        }
        for index, material in enumerate(materials, start=1)
    ])
    recommender = ContentKnowledgeRecommender().fit(catalog)

    results = recommender.recommend("water bottle", top_k=10)

    assert len(results) == 10
    assert all(
        result["final_score"]
        == round(0.35 * result["relevance_score"] + 0.65 * result["eco_score"], 4)
        for result in results
    )
    assert [item["final_score"] for item in results] == sorted(
        (item["final_score"] for item in results), reverse=True
    )
    assert all(result["carbon_rating"] is None for result in results)

    products = to_product_contract(results)
    assert set(products[0]) == {
        "id",
        "title",
        "category",
        "material",
        "price",
        "eco_score",
        "carbon_rating",
        "relevance_score",
        "final_score",
    }
    assert not any("image" in key.lower() for product in products for key in product)


def test_recommend_endpoint_adds_product_contract_without_removing_legacy_fields(
    sample_metadata, monkeypatch
):
    recommender = ContentKnowledgeRecommender().fit(sample_metadata)
    monkeypatch.setattr(model_manager, "is_ready", True)
    monkeypatch.setattr(model_manager, "ck_recommender", recommender)

    response = TestClient(app).post(
        "/api/recommend",
        json={"query": "water bottle", "top_k": 5},
    )
    assert response.status_code == 200
    response = response.json()

    assert response["status"] == "success"
    assert response["count"] == len(response["products"])
    assert response["recommendations"]
    assert response["pareto_optimal_products"] is not None
    assert set(response["products"][0]) == {
        "id",
        "title",
        "category",
        "material",
        "price",
        "eco_score",
        "carbon_rating",
        "relevance_score",
        "final_score",
    }


def test_collaborative_recommender(sample_reviews):
    cf = CollaborativeFilteringRecommender()
    cf.fit(sample_reviews)
    recs = cf.get_recommendations_for_item('PROD_001', top_k=2)
    assert len(recs) > 0


def test_evaluator_does_not_infer_relevance_from_catalog_metadata(sample_metadata):
    evaluator = ModelEvaluator(metadata_df=sample_metadata)
    held_out = {"PROD_002"}
    training_items = {"PROD_001"}

    relevant = evaluator._expand_relevant_set(
        held_out,
        training_items,
        pd.DataFrame(),
        "U1",
    )

    assert relevant == held_out


def test_fastapi_endpoints():
    client = TestClient(app)
    
    # Health check
    response = client.get("/api/health")
    assert response.status_code == 200
    assert "status" in response.json()
    
    # Model status
    response = client.get("/api/model-status")
    assert response.status_code == 200
    
    # Products (if ready)
    if model_manager.is_ready:
        res_prod = client.get("/api/products?limit=5")
        assert res_prod.status_code == 200
        
        res_cats = client.get("/api/categories")
        assert res_cats.status_code == 200
        
        res_eval = client.get("/api/evaluation")
        assert res_eval.status_code == 200


def test_evaluation_endpoint_reports_measured_results():
    client = TestClient(app)

    response = client.get("/api/evaluation")

    if not model_manager.evaluation_results.get("5"):
        assert response.status_code == 503
        assert "No training evaluation" in response.json()["detail"]
        return

    assert response.status_code == 200
    results = response.json()
    assert results["metadata"]["k"] == 5
    assert results["metadata"]["datasetDescription"]
    assert results["metadata"]["latencyNote"] == (
        "Latency was not measured in this training run."
    )
    architectures = {item["name"]: item for item in results["architectures"]}
    assert set(architectures) == {"Popularity Baseline", "EcoRank (Proposed)"}
    measured = model_manager.evaluation_results["5"][
        "Content-Knowledge Hybrid (EcoRank)"
    ]
    assert architectures["EcoRank (Proposed)"]["precision"] == measured["Precision@5"]
