"""
Pydantic Models for EcoRank API request/response validation.
Updated for Cascaded Content-Knowledge Hybrid architecture.
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class SearchRecommendRequest(BaseModel):
    """Primary query-based recommendation request (new architecture)."""
    query: str = Field(..., description="Natural language product search query")
    user_preferences: Optional[Dict[str, str]] = Field(
        default=None,
        description=(
            'Onboarding preference dict with keys:\n'
            '  "stance": "Strictly Sustainable" | "Balanced" | "Relevance-First"\n'
            '  "price_sensitivity": "Budget-Driven" | "Balanced" | "Quality-First"'
        )
    )
    weights: Optional[Dict[str, float]] = Field(
        default=None,
        description=(
            "Optional non-negative ranking weights: w_rel, w_eco, w_val, and w_rat. "
            "The backend normalizes them to sum to 1."
        ),
    )
    top_k: int = Field(10, ge=1, le=50, description="Number of recommendations to return")
    category: Optional[str] = Field(None, description="Category filter (use 'All Categories' or None to skip)")


class OptimizeRequest(BaseModel):
    """Comparative analytics / manual weight override request."""
    query: str = Field(..., description="Natural language product search query")
    user_preferences: Optional[Dict[str, str]] = None
    # Manual weight overrides (will be L1-normalised server-side)
    w_rel: float = Field(0.35, ge=0.0, le=1.0, description="Relevance weight")
    w_eco: float = Field(0.35, ge=0.0, le=1.0, description="Eco-Score weight")
    w_val: float = Field(0.15, ge=0.0, le=1.0, description="Value (price) weight")
    w_rat: float = Field(0.15, ge=0.0, le=1.0, description="Rating weight")
    top_k: int = Field(10, ge=1, le=50)
    category: Optional[str] = None
    include_pareto: bool = True


class SustainabilityRequest(BaseModel):
    product_id: str


class ProductResponse(BaseModel):
    product_id: str
    title: str
    main_category: str
    price: float
    average_rating: float
    rating_number: int
    features: Optional[List[str]] = []
    description: Optional[List[str]] = []
    sustainability_score: Optional[float] = None
    content_text: Optional[str] = None


class RecommendationItem(BaseModel):
    product_id: str
    title: str
    main_category: str
    price: float
    average_rating: float
    rating_number: int
    # Scores
    rel_score: float
    eco_score: float
    val_norm: float
    rat_norm: float
    bayesian_rating: float
    ecorank_score: float
    ecorank_rank: int
    # Pareto
    is_pareto: bool
    is_pareto_optimal: bool
    # Explanation
    explanation: str
    weights_used: Optional[Dict[str, float]] = None
    # Backward-compat aliases
    relevance_score: Optional[float] = None
    sustainability_score: Optional[float] = None
    hybrid_score: Optional[float] = None


class RecommendResponse(BaseModel):
    query: str
    weights_used: Dict[str, float]
    recommendations: List[RecommendationItem]
    total: int


class EvaluationResponse(BaseModel):
    k_values: List[int]
    comparison: Dict[str, Any]
    summary: str
