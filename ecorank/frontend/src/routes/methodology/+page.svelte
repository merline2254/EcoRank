<script lang="ts">
  const sections = [
    { title:'1. Dataset', content:`Training defaults to the authentic Amazon Reviews 2023 dataset from McAuley-Lab/Amazon-Reviews-2023 (Hou et al., 2024), streamed from Hugging Face. The sample covers Home & Kitchen, Beauty & Personal Care, and Patio, Lawn & Garden; the trainer records actual products, reviews, users, and category counts in its training manifest.\n\nReview fields: user_id, parent_asin, rating, timestamp, title, text, category\nMetadata fields: parent_asin, title, features, description, price, categories, main_category, average_rating, rating_number\n\nOnly reviews whose parent_asin matches an ingested product are retained. The synthetic AmazonReviews2023-style generator is available only through the explicit --dataset synthetic option.` },
    { title:'2. Content Retrieval', content:`Uses TF-IDF on product title + features + description.\n\n• Vocabulary: up to 10,000 terms; English stopwords removed\n• Similarity: cosine similarity between the query vector and catalog vectors\n• Candidate threshold: relevance score > 0.03\n• Seen-item filtering is supported for offline evaluation` },
    { title:'3. Rating Signal', content:`Catalog ratings use Bayesian smoothing:\n\nWR = (v / (v + m)) × R + (m / (v + m)) × C\n\n• v = product rating count; R = product average rating\n• m = 5 minimum-review smoothing strength; C = 4.06 catalog prior\n• Normalized rating signal = (WR − 1) / 4` },
    { title:'4. Preference-Weighted EcoRank', content:`The active recommender combines relevance, eco proxy score, inverse price, and smoothed rating:\n\nEcoRank = w_rel × relevance + w_eco × eco_score + w_val × value + w_rat × rating\n\nDefault weights are 0.65, 0.15, 0.10, and 0.10. Users may adjust all four weights in the search UI; weights are normalized to sum to 1. This application does not currently combine collaborative-filtering scores.` },
    { title:'5. Sustainability Proxy Scoring', content:`8 keyword-based eco-indicators analyzed from product text (equal weights, uniform importance):\n\n1. Organic          (w=0.125) — organic, usda organic, gots certified, pesticide-free, bio-based\n2. Recycled         (w=0.125) — recycled, post-consumer, upcycled, repurposed, circular\n3. Biodegradable    (w=0.125) — biodegradable, compostable, decomposable, plant-based, zero-waste\n4. Energy Efficient (w=0.125) — energy-efficient, energy star, low power, solar, renewable, led\n5. Natural Materials(w=0.125) — bamboo, stainless steel, glass, cotton, linen, wood, ceramic, hemp\n6. Chemical Free    (w=0.125) — bpa-free, non-toxic, pfas-free, pfoa-free, lead-free, paraben free\n7. Plastic Free     (w=0.125) — plastic-free, zero plastic, no plastic, plastic-free packaging\n8. Fair Trade       (w=0.125) — fair trade, fair-trade, ethically made, artisan crafted\n\nScoring: score = 1 − exp(−0.8 × keyword_count)  [saturation curve with negation filtering]\nTotal = Σ (indicator_score × 0.125)  ∈ [0, 1]\n\nPROXY SCORES — not official environmental certifications.` },
    { title:'6. Score Normalization', content:`Relevance is cosine similarity; the eco score is a saturating weighted-keyword score; value is inverse min-max price among candidates; and rating is Bayesian-smoothed then mapped from [1, 5] to [0, 1].\n\nThe preference-derived weights are L1-normalized to sum to 1. The preference inputs adjust weights; they are not a separate fifth item-level score.` },
    { title:'7. Pareto Analysis', content:`Pareto-optimality: Solution X dominates Y if X ≥ Y on all objectives AND X > Y on at least one.\nA Pareto-optimal product is not dominated by any other on the Relevance-Sustainability frontier.\n\nEcoRank identifies Pareto-optimal products and visualizes them as a scatter plot (Relevance vs. Sustainability).` },
    { title:'8. Evaluation', content:`Per-user chronological leave-last-out:\n  • Users with at least three distinct interactions contribute their latest interaction as a held-out test item\n  • Only held-out 4–5-star reviews count as relevant\n  • The content recommender query comes from the user's training history; all seen training items are excluded from results\n  • Up to 200 positive test users are sampled with a fixed seed for reproducibility\n\nMetrics: Precision@K · Recall@K · F1@K · NDCG@K · HitRate@K\nK-values compared: 5, 10\nModels actually compared: Popularity Baseline vs. EcoRank Content-Knowledge Hybrid\nLatency is not reported unless measured in that training run.` },
    { title:'9. Limitations', content:`1. Sustainability scores are proxy measures from text, not verified certifications.\n2. Dataset is a representative sample; full AmazonReviews2023 has 571M+ reviews.\n3. CF quality improves with denser user-item interaction data.\n4. Preference matching uses keyword search, not semantic embeddings.\n5. Cold-start: new users/items receive popularity-based fallbacks.\n6. Models are retrained offline — no real-time updates.` },
  ];
</script>

<svelte:head><title>Methodology — EcoRank</title></svelte:head>

<div style="margin-bottom:1.5rem;" class="animate-slide-up">
  <h1 class="page-title">Methodology</h1>
  <p style="color:#64748b; font-size:0.875rem; margin-top:4px;">Complete technical methodology: dataset, models, scoring, optimization, and evaluation.</p>
</div>

<!-- Abstract -->
<div class="hero-glass" style="padding:1.5rem; margin-bottom:2rem;">
  <div>
    <h2 style="font-size:1.1rem; font-weight:700; color:#0f172a; margin-bottom:8px;">Abstract</h2>
    <p style="font-size:0.875rem; color:#475569; line-height:1.7;">
      EcoRank ranks products by balancing query relevance with sustainability objectives.
      It combines TF-IDF content retrieval, a sustainability keyword proxy, Bayesian-smoothed ratings, and inverse-price value
      using preference-adjusted weights, then applies Pareto analysis to relevance and sustainability.
      Sustainability is scored via a transparent keyword-based proxy from the AmazonReviews2023 dataset (Hou et al., 2024).
      The framework supports Pareto frontier analysis and natural language explanations for every recommendation.
    </p>
  </div>
</div>

<!-- Formula -->
<div class="card" style="margin-bottom:2rem; background:#f0fdf4; border-color:#bbf7d0;">
  <h2 style="font-weight:600; color:#15803d; font-size:0.875rem; margin-bottom:10px;">EcoRank Formula</h2>
  <div style="font-family:monospace; font-size:0.875rem; color:#0f172a; line-height:2;">
    <div>EcoRank(p) = w₁ × Relevance(p) + w₂ × Sustainability(p) + w₃ × Rating(p)</div>
    <div style="margin-left:5rem; color:#475569;">+ w₄ × PreferenceMatch(p) + w₅ × Value(p)</div>
    <div style="color:#64748b; font-size:0.75rem; margin-top:4px;">s.t. w₁ + w₂ + w₃ + w₄ + w₅ = 1</div>
    <div style="color:#64748b; font-size:0.75rem;">Where Relevance(p) = α × ContentScore(p) + (1−α) × CollaborativeScore(p)</div>
  </div>
</div>

<!-- Sections -->
<div style="display:flex; flex-direction:column; gap:1rem;">
  {#each sections as sec}
    <div class="card methodology-card">
      <h2 style="font-weight:600; color:#0f172a; margin-bottom:10px;">
        {sec.title}
      </h2>
      <pre style="font-size:0.8rem; color:#475569; white-space:pre-wrap; font-family:'Inter',sans-serif; line-height:1.6; margin:0;">{sec.content}</pre>
    </div>
  {/each}
</div>

<!-- Citation -->
<div class="card" style="margin-top:2rem; border-color:#e2e8f0;">
  <h2 style="font-weight:600; color:#0f172a; font-size:0.875rem; margin-bottom:10px;">Dataset Citation</h2>
  <pre style="font-size:0.75rem; color:#475569; font-family:'JetBrains Mono',monospace; background:#f8fafc; border:1px solid #e2e8f0; padding:12px; border-radius:8px; overflow-x:auto; margin:0;">{`@article{hou2024bridging,
  title={Bridging Language and Items for Retrieval and Recommendation},
  author={Hou, Yupeng and Li, Jiacheng and He, Zhankui and Yan, An and Chen, Xiusi and McAuley, Julian},
  journal={arXiv preprint arXiv:2403.03952},
  year={2024}
}`}</pre>
</div>
