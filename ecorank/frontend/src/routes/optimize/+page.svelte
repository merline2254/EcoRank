<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '../../services/api.js';
  import LoadingSpinner from '../../components/LoadingSpinner.svelte';
  import ProductCard from '../../components/ProductCard.svelte';
  import ProductSearchBar from '../../components/ProductSearchBar.svelte';
  import Chart from '../../components/Chart.svelte';
  import { preferenceStore } from '../../lib/preferenceStore.js';

  let selectedProduct: any = $state(null);
  let selectedProductId = $state('');
  let results: any = $state(null);
  let loading = $state(false);
  let error = $state('');

  let activePreset = $state<'relevance' | 'sustainability' | 'balanced' | 'custom'>('balanced');

  let weights = $state({
    relevance: 0.35,
    sustainability: 0.25,
    rating: 0.20,
    preference: 0.10,
    value: 0.10
  });

  let weightLevels = $state<{ [key: string]: 'low' | 'medium' | 'high' }>({
    relevance: 'high',
    sustainability: 'medium',
    rating: 'medium',
    preference: 'low',
    value: 'low'
  });

  const LEVEL_FACTORS = { low: 1, medium: 2, high: 4 };

  function updateWeightsFromLevels() {
    activePreset = 'custom';
    let total = 0;
    for (const k in weightLevels) {
      total += LEVEL_FACTORS[weightLevels[k]];
    }
    const newW: any = {};
    for (const k in weightLevels) {
      newW[k] = Math.round((LEVEL_FACTORS[weightLevels[k]] / total) * 100) / 100;
    }
    weights = newW;
    if (selectedProductId) runOptimization();
  }

  function syncLevelsFromWeights() {
    const w = weights as any;
    for (const key of Object.keys(weightLevels)) {
      const val = w[key] || 0.2;
      if (val < 0.15) weightLevels[key] = 'low';
      else if (val <= 0.30) weightLevels[key] = 'medium';
      else weightLevels[key] = 'high';
    }
  }

  let topK = $state(10);
  let alpha = $state(0.5);
  let includePareto = $state(true);

  const quickChips = [
    { label: 'Water Bottle', query: 'water bottle' },
    { label: 'Dish Soap', query: 'dish soap' },
    { label: 'Cutting Board', query: 'cutting board' },
    { label: 'Shampoo Bar', query: 'shampoo' },
    { label: 'T-Shirt', query: 'cotton shirt' }
  ];

  onMount(() => {
    const unsub = preferenceStore.subscribe((prefs) => {
      const { weights: newWeights } = preferenceStore.toWeights(prefs);
      weights = newWeights;
      syncLevelsFromWeights();
      activePreset = 'custom';
    });
    
    // Auto-search default item for fast demonstration
    searchAndSelectFirst('water bottle');
    
    return () => unsub();
  });

  async function searchAndSelectFirst(query: string) {
    loading = true;
    error = '';
    try {
      const res = await api.products({ search: query, limit: 10 });
      const prods = res.products || [];
      if (prods.length > 0) {
        selectedProduct = prods[0];
        selectedProductId = prods[0].product_id || prods[0].parent_asin;
        await runOptimization();
      }
    } catch (e: any) {
      error = e.message;
    }
    loading = false;
  }

  function handleProductSelect(product: any) {
    selectedProduct = product;
    selectedProductId = product.product_id || product.parent_asin;
    runOptimization();
  }

  function normalizeWeights() {
    const total = Object.values(weights).reduce((a: number, b: any) => a + b, 0) as number;
    if (total > 0) {
      const w = weights as any;
      Object.keys(w).forEach(k => w[k] = Math.round((w[k] / total) * 100) / 100);
      weights = { ...w };
    }
  }

  function setPreset(type: 'relevance' | 'sustainability' | 'balanced') {
    activePreset = type;
    if (type === 'relevance') {
      weights = { relevance: 0.60, sustainability: 0.10, rating: 0.15, preference: 0.10, value: 0.05 };
    } else if (type === 'sustainability') {
      weights = { relevance: 0.15, sustainability: 0.55, rating: 0.10, preference: 0.10, value: 0.10 };
    } else {
      weights = { relevance: 0.35, sustainability: 0.25, rating: 0.20, preference: 0.10, value: 0.10 };
    }
    syncLevelsFromWeights();
    if (selectedProductId) runOptimization();
  }

  async function runOptimization() {
    if (!selectedProductId) {
      error = 'Please select or search a product first.';
      return;
    }
    normalizeWeights();
    loading = true;
    error = '';
    try {
      results = await api.optimize({
        product_id: selectedProductId,
        relevance_weight: (weights as any).relevance,
        sustainability_weight: (weights as any).sustainability,
        rating_weight: (weights as any).rating,
        preference_weight: (weights as any).preference,
        value_weight: (weights as any).value,
        top_k: parseInt(String(topK)),
        alpha: parseFloat(String(alpha)),
        include_pareto: includePareto,
      });
    } catch (e: any) {
      error = e.message;
    }
    loading = false;
  }

  let weightTotal = $derived(Object.values(weights).reduce((a: number, b: any) => a + b, 0) as number);

  // 2D Non-Dominated Pareto Boundary Scatter Plot
  let paretoScatterChart = $derived.by(() => {
    if (!results || !results.recommendations) return null;
    const recs = results.recommendations;

    const nonParetoPoints = recs
      .filter((r: any) => !r.is_pareto_optimal)
      .map((r: any) => ({ x: Math.round((r.relevance_score || 0) * 100), y: Math.round((r.sustainability_score || 0) * 100), title: r.title }));

    const paretoPoints = recs
      .filter((r: any) => r.is_pareto_optimal)
      .map((r: any) => ({ x: Math.round((r.relevance_score || 0) * 100), y: Math.round((r.sustainability_score || 0) * 100), title: r.title }));

    const sortedPareto = [...paretoPoints].sort((a, b) => a.x - b.x);

    return {
      datasets: [
        {
          label: 'Standard Candidates',
          data: nonParetoPoints,
          backgroundColor: 'rgba(148, 163, 184, 0.6)',
          borderColor: '#64748b',
          pointRadius: 6,
          pointHoverRadius: 9,
        },
        {
          label: 'Pareto Optimal Candidates',
          data: paretoPoints,
          backgroundColor: 'rgba(34, 197, 94, 0.9)',
          borderColor: '#4ade80',
          pointRadius: 9,
          pointHoverRadius: 12,
        },
        {
          label: 'Pareto Frontier Step',
          data: sortedPareto,
          type: 'line',
          borderColor: '#22c55e',
          borderWidth: 2,
          borderDash: [5, 5],
          fill: false,
          pointRadius: 0,
        }
      ]
    };
  });

  const weightConfig = [
    { key: 'relevance', label: '1. Relevance (w₁)' },
    { key: 'sustainability', label: '2. Sustainability Proxy (w₂)' },
    { key: 'rating', label: '3. Rating Quality (w₃)' },
    { key: 'preference', label: '4. User Preference Match (w₄)' },
    { key: 'value', label: '5. Price Value (w₅)' },
  ];
</script>

<svelte:head><title>Optimization — EcoRank</title></svelte:head>

<div style="margin-bottom:1.5rem;" class="animate-slide-up">
  <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px;">
    <div>
      <h1 class="page-title">Multi-Objective Optimization Matrix</h1>
      <p style="color:#94a3b8; font-size:0.875rem; margin-top:4px;">
        Post-Processing Re-Ranking Engine: Balance candidate relevance with EcoRank Sustainability Proxy Scores using interactive weights.
      </p>
    </div>
    <button class="btn btn-teal" onclick={() => preferenceStore.openModal()} style="font-size:0.8rem; padding:8px 14px;">
      User Eco Profile Modal
    </button>
  </div>
  <div style="margin-top:10px; display:inline-block; background:#0f172a; border:1px solid #1e293b; padding:6px 12px; border-radius:6px; font-family:monospace; font-size:0.8rem; color:#4ade80;">
    EcoRank(p) = w₁×Relevance + w₂×Sustainability + w₃×Rating + w₄×Preference + w₅×Value
  </div>
</div>

<div style="display:grid; grid-template-columns:340px 1fr; gap:1.5rem; align-items:start;">
  <!-- Controls Column -->
  <div style="display:flex; flex-direction:column; gap:1rem;">

    <!-- Search Input Card with Layering Fix & Autocomplete Dropdown -->
    <div class="card" style="padding:1rem; position:relative; z-index:40;">
      <h2 style="font-weight:600; color:white; font-size:0.875rem; margin-bottom:10px;">Select Query Product</h2>
      
      <!-- Search Component in Relative Container with z-50 Dropdown -->
      <ProductSearchBar
        onSelect={handleProductSelect}
        placeholder="Type to search e.g. water bottle..."
        initialQuery={selectedProduct?.title || ''}
      />

      <!-- Quick Chips -->
      <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:10px; margin-bottom:8px;">
        {#each quickChips as chip}
          <button
            type="button"
            class="badge-blue"
            style="cursor:pointer; border:1px solid #334155; padding:4px 8px; font-size:0.75rem;"
            onclick={() => searchAndSelectFirst(chip.query)}
          >
            {chip.label}
          </button>
        {/each}
      </div>

      {#if selectedProduct}
        <div style="padding:6px 10px; background:rgba(5,46,22,0.4); border:1px solid rgba(22,101,52,0.5); border-radius:6px; font-size:0.75rem; color:#4ade80;">
          <b>Query Seed:</b> {selectedProduct.title.slice(0, 26)}...
        </div>
      {/if}
    </div>

    <!-- 3 One-Click Presets -->
    <div class="card" style="padding:1rem;">
      <h3 style="font-size:0.75rem; color:#64748b; text-transform:uppercase; letter-spacing:0.05em; margin-bottom:8px;">1-Click Optimization Presets</h3>
      <div style="display:flex; flex-direction:column; gap:6px;">
        <button
          class="btn {activePreset === 'relevance' ? 'btn-primary' : 'btn-ghost'}"
          style="justify-content:flex-start; font-size:0.78rem; padding:8px; border:{activePreset==='relevance'?'1px solid #22c55e':''};"
          onclick={() => setPreset('relevance')}>
          Relevance-First (w₁=60%, w₂=10%, w₃=15%, w₄=10%, w₅=5%)
        </button>
        <button
          class="btn {activePreset === 'sustainability' ? 'btn-primary' : 'btn-ghost'}"
          style="justify-content:flex-start; font-size:0.78rem; padding:8px; border:{activePreset==='sustainability'?'1px solid #22c55e':''};"
          onclick={() => setPreset('sustainability')}>
          Sustainability-First (w₁=15%, w₂=55%, w₃=10%, w₄=10%, w₅=10%)
        </button>
        <button
          class="btn {activePreset === 'balanced' ? 'btn-primary' : 'btn-ghost'}"
          style="justify-content:flex-start; font-size:0.78rem; padding:8px; border:{activePreset==='balanced'?'1px solid #22c55e':''};"
          onclick={() => setPreset('balanced')}>
          Balanced Default (w₁=35%, w₂=25%, w₃=20%, w₄=10%, w₅=10%)
        </button>
      </div>
    </div>

    <!-- Objective Weight Controls -->
    <div class="card" style="padding:1rem;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
        <h2 style="font-weight:600; color:white; font-size:0.875rem;">Interactive Objective Weights</h2>
        <span class="badge-eco" style="font-size:0.65rem; padding:2px 6px;">Auto-Normalized</span>
      </div>
      <p style="font-size:0.7rem; color:#64748b; margin-bottom:12px;">Select Low, Medium, or High priority for re-ranking</p>

      {#each weightConfig as w}
        <div style="margin-bottom:12px;">
          <div style="display:flex; justify-content:space-between; font-size:0.75rem; margin-bottom:4px;">
            <span style="color:#cbd5e1; font-weight:500;">{w.label}</span>
            <span style="font-family:monospace; color:#4ade80; font-weight:600;">{((weights as any)[w.key]*100).toFixed(0)}%</span>
          </div>
          <div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:4px; background:rgba(15,23,42,0.6); padding:3px; border-radius:6px; border:1px solid #1e293b;">
            <button
              type="button"
              class="btn {weightLevels[w.key] === 'low' ? 'btn-secondary' : 'btn-ghost'}"
              style="font-size:0.7rem; padding:4px 0; min-height:0; font-weight:600; justify-content:center;"
              onclick={() => { weightLevels[w.key] = 'low'; updateWeightsFromLevels(); }}>
              Low
            </button>
            <button
              type="button"
              class="btn {weightLevels[w.key] === 'medium' ? 'btn-teal' : 'btn-ghost'}"
              style="font-size:0.7rem; padding:4px 0; min-height:0; font-weight:600; justify-content:center;"
              onclick={() => { weightLevels[w.key] = 'medium'; updateWeightsFromLevels(); }}>
              Medium
            </button>
            <button
              type="button"
              class="btn {weightLevels[w.key] === 'high' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size:0.7rem; padding:4px 0; min-height:0; font-weight:600; justify-content:center;"
              onclick={() => { weightLevels[w.key] = 'high'; updateWeightsFromLevels(); }}>
              High
            </button>
          </div>
        </div>
      {/each}

      <div style="display:flex; align-items:center; gap:8px; margin-top:12px; padding-top:8px; border-top:1px solid #1e293b;">
        <label style="font-size:0.75rem; color:#cbd5e1; display:flex; align-items:center; gap:6px; cursor:pointer;">
          <input type="checkbox" bind:checked={includePareto} style="accent-color:#22c55e;" />
          Tag Non-Dominated Pareto Boundary
        </label>
      </div>
    </div>

    <!-- Action Button -->
    <button
      class="btn btn-primary"
      style="width:100%; padding:12px; font-size:0.9rem; font-weight:600;"
      onclick={runOptimization}
      disabled={loading || !selectedProductId}
    >
      {#if loading}
        <div style="width:16px; height:16px; border:2px solid white; border-top-color:transparent; border-radius:50%; animation:spin 1s linear infinite;"></div>
        Re-Ranking Candidates...
      {:else}
        Run EcoRank Re-Ranking
      {/if}
    </button>
  </div>

  <!-- Results Column -->
  <div style="display:flex; flex-direction:column; gap:1.5rem;">
    {#if error}
      <div class="card" style="border-color:rgba(153,27,27,0.4); background:rgba(69,10,10,0.2);">
        <p style="color:#fca5a5; font-size:0.875rem;">{error}</p>
      </div>
    {/if}

    {#if loading}
      <LoadingSpinner message="Evaluating multi-objective scores and Non-Dominated Pareto Boundary..." size="lg" />
    {:else if results}
      <!-- Applied Weights Normalized Bar -->
      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
          <h3 style="font-weight:600; color:white; font-size:0.875rem;">Active Objective Weight Distribution (Auto-Normalized)</h3>
          <span class="badge-eco">Preset: {activePreset.toUpperCase()}</span>
        </div>
        <div style="display:grid; grid-template-columns:repeat(5,1fr); gap:8px;">
          {#each Object.entries(results.weights_normalized||{}) as [k, v]}
            <div style="text-align:center; padding:10px; background:rgba(30,41,59,0.6); border-radius:8px; border:1px solid #1e293b;">
              <div style="font-size:1.1rem; font-weight:700; color:#4ade80;">{((v as number)*100).toFixed(0)}%</div>
              <div style="font-size:0.65rem; color:#64748b; text-transform:capitalize; margin-top:2px;">{k.replace(/_/g,' ')}</div>
            </div>
          {/each}
        </div>
      </div>

      <!-- 2D Non-Dominated Pareto Boundary Scatter Plot -->
      {#if paretoScatterChart}
        <div class="card">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
            <h3 style="font-weight:600; color:white; font-size:0.875rem;">2D Non-Dominated Pareto Frontier Scatter Plot</h3>
            <span style="font-size:0.75rem; color:#4ade80; font-family:monospace;">Relevance × Sustainability Proxy</span>
          </div>
          <p style="font-size:0.75rem; color:#64748b; margin-bottom:12px;">
            Candidates on the green Pareto boundary offer non-dominated trade-offs: no other product achieves higher relevance AND higher sustainability simultaneously.
          </p>
          <Chart
            type="scatter"
            data={paretoScatterChart}
            height={220}
            options={{
              plugins: { legend: { position: 'top' } },
              scales: {
                x: { title: { display: true, text: 'Hybrid Relevance Score (%)', color: '#94a3b8' }, min: 0, max: 100 },
                y: { title: { display: true, text: 'EcoRank Sustainability Proxy Score (%)', color: '#94a3b8' }, min: 0, max: 100 }
              }
            }}
          />
        </div>
      {/if}

      <!-- Pareto Frontier Highlights -->
      {#if results.pareto_optimal_products?.length > 0}
        <div class="card" style="border-color:rgba(34,197,94,0.4); background:linear-gradient(135deg, rgba(5,46,22,0.5), rgba(15,23,42,0.8));">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
            <h3 style="font-weight:700; color:#4ade80; font-size:0.9rem; margin:0;">Tagged Candidates: Pareto Optimal ({results.pareto_optimal_products.length})</h3>
            <span style="font-size:0.7rem; color:#94a3b8;">Optimal Trade-off Set</span>
          </div>
          <p style="font-size:0.75rem; color:#cbd5e1; margin-bottom:12px;">
            These candidates satisfy Pareto efficiency across Relevance vs Eco Proxy Score.
          </p>
          <div style="display:flex; flex-direction:column; gap:10px;">
            {#each results.pareto_optimal_products as p}
              <ProductCard product={p} compact={true} />
            {/each}
          </div>
        </div>
      {/if}

      <!-- All Re-ranked Results with XAI Cards -->
      <div>
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
          <h3 class="section-title">EcoRank Re-Ranked Output Cards ({results.recommendations?.length})</h3>
          <span style="font-size:0.75rem; color:#94a3b8;">Explainable AI (XAI) Rule-Based Output Cards</span>
        </div>
        <div style="display:flex; flex-direction:column; gap:10px;">
          {#each (results.recommendations||[]) as rec, i}
            <ProductCard product={rec} rank={rec.ecorank_rank||i+1} compact={false} />
          {/each}
        </div>
      </div>
    {:else}
      <div class="card" style="border-style:dashed; border-color:#334155; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:4rem 2rem; text-align:center;">
        <h3 style="font-weight:600; color:#cbd5e1; margin-bottom:8px;">Configure Optimization Matrix</h3>
        <p style="font-size:0.875rem; color:#64748b; max-width:24rem;">
          Search or select a query product on the left to see live EcoRank multi-objective re-ranking.
        </p>
      </div>
    {/if}
  </div>
</div>

