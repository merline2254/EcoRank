<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '../../services/api.js';
  import ProductCard from '../../components/ProductCard.svelte';
  import ProductSearchBar from '../../components/ProductSearchBar.svelte';
  import LoadingSpinner from '../../components/LoadingSpinner.svelte';
  import { preferenceStore } from '../../lib/preferenceStore.js';

  // ─── State ────────────────────────────────────────────────────────
  let categories: string[]  = $state([]);
  let selectedCategory       = $state('');
  let topK                   = $state(10);
  let searchQuery            = $state('water bottle');

  /**
   * L1-normalised 4-weight vector matching ContentKnowledgeRecommender.
   * Keys: w_rel, w_eco, w_val, w_rat
   */
  let weights = $state({ w_rel: 0.65, w_eco: 0.15, w_val: 0.1, w_rat: 0.1 });

  /** Backend preference dict for derive_weights() */
  let backendPrefs = $state<Record<string, string>>({ stance: 'Balanced', price_sensitivity: 'Balanced' });

  let mode = $state<'search_results' | 'seed_recommendations'>('search_results');
  let searchProductsList: any[] = $state([]);
  let recommendations: any[]    = $state([]);
  let loading = $state(false);
  let error   = $state('');
  let ecoKeywords   = $state('');

  // ─── Weight Level Picker ─────────────────────────────────────────
  const WEIGHT_LABELS: Record<string, string> = {
    w_rel: 'Relevance',
    w_eco: 'Eco-Score',
    w_val: 'Value (Price)',
    w_rat: 'Rating'
  };

  let weightLevels = $state<{ [key: string]: 'low' | 'medium' | 'high' }>({
    w_rel: 'high',
    w_eco: 'high',
    w_val: 'medium',
    w_rat: 'medium'
  });

  const LEVEL_FACTORS = { low: 1, medium: 2, high: 4 };

  function updateWeightsFromLevels() {
    let total = 0;
    for (const k in weightLevels) total += LEVEL_FACTORS[weightLevels[k]];
    const newW: any = {};
    for (const k in weightLevels) {
      newW[k] = Math.round((LEVEL_FACTORS[weightLevels[k]] / total) * 100) / 100;
    }
    weights = newW;
    if (mode === 'search_results') executeSearch();
    else if (mode === 'seed_recommendations') runQueryRecommendations();
  }

  function syncLevelsFromWeights() {
    const w = weights as any;
    for (const key of Object.keys(weightLevels)) {
      const val = w[key] ?? 0.25;
      if (val < 0.15)       weightLevels[key] = 'low';
      else if (val <= 0.30) weightLevels[key] = 'medium';
      else                  weightLevels[key] = 'high';
    }
  }

  // ─── Mount ───────────────────────────────────────────────────────
  onMount(() => {
    api.categories().then((r) => { categories = r.categories || []; }).catch(() => {});

    const unsub = preferenceStore.subscribe((prefs) => {
      const { weights: newW, keywords } = preferenceStore.toWeights(prefs);
      weights = { w_rel: newW.w_rel, w_eco: newW.w_eco, w_val: newW.w_val, w_rat: newW.w_rat };
      backendPrefs = preferenceStore.toBackendPreferences(prefs);
      ecoKeywords = keywords;
      syncLevelsFromWeights();
      if (keywords) executeSearch('water bottle');
      else syncLevelsFromWeights();
    });

    return () => unsub();
  });

  // ─── Deduplication ──────────────────────────────────────────────
  function deduplicate(items: any[]) {
    const seenAsin = new Set<string>();
    const seenTitle = new Set<string>();
    const res = [];
    for (const item of items) {
      const asin  = item.product_id || item.parent_asin;
      const title = (item.title || '').replace(/\s*\([^)]*Edition\)/gi, '').trim().toLowerCase();
      if (asin && !seenAsin.has(asin) && title && !seenTitle.has(title)) {
        seenAsin.add(asin);
        seenTitle.add(title);
        res.push(item);
      }
    }
    return res;
  }

  // ─── Search ─────────────────────────────────────────────────────
  async function executeSearch(queryToRun?: string) {
    const q = queryToRun !== undefined ? queryToRun : searchQuery;
    if (!q.trim()) return;

    searchQuery   = q;
    loading       = true;
    error         = '';
    mode          = 'search_results';
    recommendations = [];

    try {
      const res = await api.recommend({
        query: q.trim(),
        user_preferences: backendPrefs,
        weights,
        top_k: parseInt(String(topK)),
        category: selectedCategory || undefined,
      });
      searchProductsList = deduplicate(res.recommendations || []);

    } catch (e: any) {
      error = 'Search failed: ' + e.message;
      searchProductsList = [];
    }

    loading = false;
  }

  // ─── Cascaded Hybrid Recommendations (query-based) ───────────────
  async function runQueryRecommendations(query?: string) {
    const q = query || searchQuery;
    if (!q.trim()) return;

    loading = true;
    error   = '';
    mode    = 'seed_recommendations';

    try {
      const res = await api.ecorank({
        query:            q.trim(),
        user_preferences: backendPrefs,
        weights,
        top_k:            parseInt(String(topK)),
        category:         selectedCategory || undefined,
      });
      recommendations = res.recommendations || [];
      // Sync weights display from server response
      if (res.weights_used) {
        weights = res.weights_used as any;
        syncLevelsFromWeights();
      }
    } catch (e: any) {
      error = e.message;
    }
    loading = false;
  }

  let weightTotal = $derived(Object.values(weights).reduce((a: number, b: any) => a + b, 0) as number);
</script>

<svelte:head><title>Recommend — EcoRank</title></svelte:head>

<!-- ── Hero Search & Filter Card ───────────────────────────────────── -->
<div class="card animate-slide-up" style="padding:1.5rem; margin-bottom:1.5rem; background:#ffffff; border:1.5px solid #e2e8f0; box-shadow:0 4px 20px rgba(0,0,0,0.04);">
  <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px; margin-bottom:1rem;">
    <div>
      <h1 class="page-title" style="font-size:1.5rem;">
        Cascaded Content-Knowledge Hybrid Recommender
      </h1>
    </div>
    <button class="btn btn-teal" onclick={() => preferenceStore.openModal()} style="font-size:0.8rem; padding:8px 14px; border-radius:8px;">
      User Eco Profile Modal
    </button>
  </div>

  <!-- Full-width search bar -->
  <ProductSearchBar
    onSelect={(p) => { searchQuery = p.title; runQueryRecommendations(p.title); }}
    onSearchSubmit={(q) => executeSearch(q)}
    placeholder="Search e.g. cutting board, water bottle, shampoo bar, thermos…"
    initialQuery={searchQuery}
  />

  <!-- Category filter chips -->
  <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:0.625rem; align-items:center;">
    <span style="font-size:0.75rem; font-weight:600; color:#64748b; margin-right:4px;">Category:</span>
    <button
      type="button"
      class="chip {selectedCategory === '' ? 'active' : ''}"
      onclick={() => { selectedCategory = ''; executeSearch(); }}
    >All</button>
    {#each categories as cat}
      <button
        type="button"
        class="chip {selectedCategory === cat ? 'active' : ''}"
        onclick={() => { selectedCategory = cat; executeSearch(); }}
      >
        {cat.replace(/_and_/gi,' & ').replace(/_/g,' ')}
      </button>
    {/each}
  </div>
</div>

<div style="display:grid; grid-template-columns:300px 1fr; gap:1.5rem; align-items:start;">

  <!-- ── LEFT: Controls ─────────────────────────────────────────── -->
  <div style="display:flex; flex-direction:column; gap:1rem;">

    <!-- Retrieval Parameters -->
    <div class="card" style="padding:1rem; display:flex; flex-direction:column; gap:12px;">
      <h2 style="font-weight:700; color:#0f172a; font-size:0.875rem;">Pipeline Parameters</h2>

      <div>
        <span style="font-size:0.75rem; font-weight:600; color:#64748b; display:block; margin-bottom:4px;">Category Filter</span>
        <select class="select" bind:value={selectedCategory} onchange={() => executeSearch()}>
          <option value="">All Categories</option>
          {#each categories as cat}
            <option value={cat}>{cat.replace(/_and_/gi,' & ').replace(/_/g,' ')}</option>
          {/each}
        </select>
      </div>

      <div>
        <span style="font-size:0.75rem; font-weight:600; color:#64748b; display:block; margin-bottom:4px;">
          Top K Results: <span style="color:#0f172a; font-family:monospace; font-weight:700;">{topK}</span>
        </span>
        <input type="range" min="1" max="20" bind:value={topK} style="width:100%; accent-color:#16a34a;" />
      </div>

      <!-- Eco keywords hint from preferences -->
      {#if ecoKeywords}
        <div style="font-size:0.7rem; color:#64748b; background:#f0fdf4; border:1px solid #bbf7d0; border-radius:6px; padding:6px 10px;">
          <span style="font-weight:600; color:#15803d;">Active eco keywords:</span> {ecoKeywords}
        </div>
      {/if}

      <!-- Architecture badge -->
      <div style="padding:6px 8px; background:#eff6ff; border:1px solid #bfdbfe; border-radius:6px; font-size:0.68rem; color:#1e40af;">
        <strong>Architecture:</strong> TF-IDF Cosine (S<sub>rel</sub>) + tanh Eco-Score + Bayesian WR + L1-Norm Weights + 2D Pareto
      </div>
    </div>

    <!-- L1-Normalised 4-Weight Objective Panel -->
    <div class="card" style="padding:1rem;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
        <h2 style="font-weight:700; color:#0f172a; font-size:0.875rem;">Objective Weights</h2>
        <span class="badge-eco" style="font-size:0.65rem; padding:2px 6px;">L1-Normalised</span>
      </div>
      <p style="font-size:0.7rem; color:#64748b; margin-bottom:12px;">
        Select priority → weights auto-normalise (Σ = 1.0)
      </p>

      {#each Object.keys(weightLevels) as key}
        <div style="margin-bottom:10px;">
          <div style="display:flex; justify-content:space-between; font-size:0.75rem; margin-bottom:4px;">
            <span style="color:#334155; font-weight:600;">{WEIGHT_LABELS[key]}</span>
            <span style="font-family:monospace; color:#16a34a; font-weight:700;">
              {(((weights as any)[key] || 0) * 100).toFixed(0)}%
            </span>
          </div>
          <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:4px; background:#f1f5f9; padding:3px; border-radius:6px; border:1px solid #cbd5e1;">
            <button
              type="button"
              class="btn {weightLevels[key] === 'low' ? 'btn-secondary' : 'btn-ghost'}"
              style="font-size:0.7rem; padding:4px 0; min-height:0; font-weight:600; justify-content:center;"
              onclick={() => { weightLevels[key] = 'low'; updateWeightsFromLevels(); }}
            >Low</button>
            <button
              type="button"
              class="btn {weightLevels[key] === 'medium' ? 'btn-teal' : 'btn-ghost'}"
              style="font-size:0.7rem; padding:4px 0; min-height:0; font-weight:600; justify-content:center;"
              onclick={() => { weightLevels[key] = 'medium'; updateWeightsFromLevels(); }}
            >Medium</button>
            <button
              type="button"
              class="btn {weightLevels[key] === 'high' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size:0.7rem; padding:4px 0; min-height:0; font-weight:600; justify-content:center;"
              onclick={() => { weightLevels[key] = 'high'; updateWeightsFromLevels(); }}
            >High</button>
          </div>
        </div>
      {/each}

      <!-- Weight formula display -->
      <div style="margin-top:8px; padding:6px 8px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px; font-size:0.65rem; color:#475569; font-family:monospace; line-height:1.6;">
        EcoRank = {(((weights as any).w_rel || 0)*100).toFixed(0)}%·S<sub>rel</sub>
        + {(((weights as any).w_eco || 0)*100).toFixed(0)}%·S<sub>eco</sub>
        + {(((weights as any).w_val || 0)*100).toFixed(0)}%·Val
        + {(((weights as any).w_rat || 0)*100).toFixed(0)}%·WR
      </div>
    </div>
  </div>

  <!-- ── RIGHT: Results ─────────────────────────────────────────── -->
  <div>
    {#if error}
      <div class="card" style="border-color:#fca5a5; background:#fef2f2; margin-bottom:1rem;">
        <p style="color:#b91c1c; font-size:0.875rem;">{error}</p>
      </div>
    {/if}

    {#if loading}
      <LoadingSpinner message="Running TF-IDF retrieval + Eco-Scorer + Bayesian smoothing + Pareto filter…" size="lg" />

    {:else if mode === 'search_results'}
      <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:1rem;">
        <div>
          <h2 class="section-title">
            Results for "<span style="color:#16a34a;">{searchQuery}</span>"
          </h2>
          <p style="font-size:0.75rem; color:#64748b; margin-top:2px;">
            Search relevance ranked with EcoRank sustainability and rating signals.
          </p>
        </div>
        <div style="display:flex; gap:8px; align-items:center;">
          <button
            class="btn btn-primary"
            style="font-size:0.75rem; padding:5px 12px;"
            onclick={() => runQueryRecommendations(searchQuery)}
          >
            Run Full CK Recommender →
          </button>
        </div>
      </div>

      {#if searchProductsList.length > 0}
        <div style="display:flex; flex-direction:column; gap:1rem;">
          {#each searchProductsList as prod}
            <div style="position:relative;">
              <ProductCard product={prod} compact={false} showHybridScore={false} />
            </div>
          {/each}
        </div>
      {:else}
        <div class="card" style="border:1px dashed #fca5a5; background:#fff5f5; padding:3.5rem 2rem; text-align:center;">
          <h3 style="font-weight:700; color:#b91c1c; font-size:1.35rem; margin-bottom:8px;">No Products Found</h3>
          <p style="color:#64748b; font-size:0.9rem; max-width:32rem; margin:0 auto 1.5rem auto; line-height:1.5;">
            No products match "<span style="color:#0f172a; font-weight:600;">{searchQuery}</span>". Try a different search.
          </p>
          <button type="button" class="btn btn-secondary" onclick={() => { searchQuery = 'water bottle'; executeSearch('water bottle'); }}>
            Reset to Water Bottle
          </button>
        </div>
      {/if}

    {:else if mode === 'seed_recommendations'}
      <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:1rem;">
        <div>
          <button class="btn btn-ghost" style="font-size:0.75rem; padding:4px 8px; margin-bottom:4px;" onclick={() => executeSearch(searchQuery)}>
            ← Back to Search Results
          </button>
          <h2 class="section-title">
            CK Hybrid Recommendations for "<span style="color:#16a34a;">{searchQuery}</span>"
          </h2>
        </div>
        <span class="badge-eco">Pareto Filtered</span>
      </div>

      <div style="display:flex; flex-direction:column; gap:1rem;">
        {#each recommendations as rec}
          <div style="position:relative;">
            <ProductCard product={rec} compact={false} showHybridScore={false} />
            {#if rec.is_pareto || rec.is_pareto_optimal}
              <div style="position:absolute; top:10px; right:10px; background:rgba(34,197,94,0.15); border:1px solid #22c55e; border-radius:6px; padding:3px 8px; font-size:0.7rem; font-weight:700; color:#16a34a;">
                ★ Pareto Optimal
              </div>
            {/if}
          </div>
        {/each}
        {#if recommendations.length === 0}
          <div class="card" style="padding:2rem; text-align:center; color:#64748b;">
            No recommendations returned. Try a broader search query.
          </div>
        {/if}
      </div>
    {/if}
  </div>

</div>
