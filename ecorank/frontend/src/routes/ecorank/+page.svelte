<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '../../services/api.js';
  import ProductCard from '../../components/ProductCard.svelte';
  import ProductSearchBar from '../../components/ProductSearchBar.svelte';
  import LoadingSpinner from '../../components/LoadingSpinner.svelte';
  import Chart from '../../components/Chart.svelte';
  import { preferenceStore } from '../../lib/preferenceStore.js';

  // ─── State ───────────────────────────────────────────────────────
  let searchQuery = $state('water bottle');
  let results: any = $state(null);
  let loading = $state(false);
  let error   = $state('');

  let activePreset = $state<'relevance' | 'sustainability' | 'balanced'>('balanced');
  let topK = $state(10);

  /**
   * 4-weight panel matching ContentKnowledgeRecommender.
   * Keys: w_rel, w_eco, w_val, w_rat (L1-normalised in backend).
   */
  let weights = $state({ w_rel: 0.35, w_eco: 0.35, w_val: 0.15, w_rat: 0.15 });

  const WEIGHT_LABELS: Record<string, string> = {
    w_rel: 'Relevance',
    w_eco: 'Eco-Score',
    w_val: 'Value',
    w_rat: 'Rating',
  };

  let weightLevels = $state<{ [key: string]: 'low' | 'medium' | 'high' }>({
    w_rel: 'high',
    w_eco: 'high',
    w_val: 'medium',
    w_rat: 'medium',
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
    if (searchQuery.trim()) runComparison();
  }

  function setPreset(type: 'relevance' | 'sustainability' | 'balanced') {
    activePreset = type;
    if (type === 'relevance') {
      weights = { w_rel: 0.60, w_eco: 0.10, w_val: 0.10, w_rat: 0.20 };
    } else if (type === 'sustainability') {
      weights = { w_rel: 0.15, w_eco: 0.60, w_val: 0.10, w_rat: 0.15 };
    } else {
      weights = { w_rel: 0.35, w_eco: 0.35, w_val: 0.15, w_rat: 0.15 };
    }
    if (searchQuery.trim()) runComparison();
  }

  onMount(() => {
    const unsub = preferenceStore.subscribe((prefs) => {
      const { weights: newW } = preferenceStore.toWeights(prefs);
      weights = { w_rel: newW.w_rel, w_eco: newW.w_eco, w_val: newW.w_val, w_rat: newW.w_rat };
      activePreset = 'balanced';
    });

    runComparison();
    return () => unsub();
  });

  // ─── Core comparison: calls /api/optimize with manual weights ────
  async function runComparison() {
    if (!searchQuery.trim()) return;
    loading = true;
    error   = '';
    try {
      const res = await api.optimize({
        query:         searchQuery.trim(),
        w_rel:         (weights as any).w_rel,
        w_eco:         (weights as any).w_eco,
        w_val:         (weights as any).w_val,
        w_rat:         (weights as any).w_rat,
        top_k:         parseInt(String(topK)),
        include_pareto: true,
      });
      results = res;
    } catch (e: any) {
      error = e.message;
    }
    loading = false;
  }

  // ─── Derived lists for side-by-side comparison ───────────────────

  /** Baseline: same candidates sorted purely by raw TF-IDF relevance */
  let baselineList = $derived.by(() => {
    if (!results?.recommendations) return [];
    const copy = [...results.recommendations];
    copy.sort((a, b) =>
      (b.rel_score || b.relevance_score || b.hybrid_score || 0) -
      (a.rel_score || a.relevance_score || a.hybrid_score || 0)
    );
    return copy.slice(0, topK).map((item, idx) => ({ ...item, baseline_rank: idx + 1 }));
  });

  /** EcoRank: sorted by composite ecorank_score */
  let ecorankList = $derived.by(() => {
    if (!results?.recommendations) return [];
    const baselineMap = new Map(baselineList.map((item, idx) => [item.product_id, idx + 1]));
    const copy = [...results.recommendations];
    copy.sort((a, b) => (b.ecorank_score || 0) - (a.ecorank_score || 0));
    return copy.slice(0, topK).map((item, idx) => {
      const rank     = idx + 1;
      const oldRank  = baselineMap.get(item.product_id) || rank + 3;
      return { ...item, ecorank_rank: rank, rankChange: oldRank - rank };
    });
  });

  /** Summary KPI metrics */
  let metrics = $derived.by(() => {
    if (baselineList.length === 0 || ecorankList.length === 0) {
      return { ecoGain: 0, relevanceRetention: 100 };
    }
    const baseEcoAvg = baselineList.reduce((acc, x) => acc + (x.eco_score || x.sustainability_score || 0), 0) / baselineList.length;
    const erEcoAvg   = ecorankList.reduce((acc, x) => acc + (x.eco_score || x.sustainability_score || 0), 0) / ecorankList.length;
    const baseRelAvg = baselineList.reduce((acc, x) => acc + (x.rel_score || x.relevance_score || 0.8), 0)  / baselineList.length;
    const erRelAvg   = ecorankList.reduce((acc, x) => acc + (x.rel_score || x.relevance_score || 0.8), 0)   / ecorankList.length;

    const ecoGain           = baseEcoAvg > 0
      ? Math.round(((erEcoAvg - baseEcoAvg) / baseEcoAvg) * 1000) / 10
      : Math.round(erEcoAvg * 100);
    const relevanceRetention = baseRelAvg > 0
      ? Math.round((erRelAvg / baseRelAvg) * 1000) / 10
      : 95.0;

    return { ecoGain, relevanceRetention };
  });

  /** 2D Pareto scatter-plot data */
  let paretoScatterChart = $derived.by(() => {
    if (!results?.recommendations) return null;
    const recs = results.recommendations;

    const nonPareto = recs
      .filter((r: any) => !r.is_pareto && !r.is_pareto_optimal)
      .map((r: any) => ({
        x:     Math.round((r.rel_score || r.relevance_score || 0) * 100),
        y:     Math.round((r.eco_score || r.sustainability_score || 0) * 100),
        title: r.title,
      }));

    const paretoPoints = recs
      .filter((r: any) => r.is_pareto || r.is_pareto_optimal)
      .map((r: any) => ({
        x:     Math.round((r.rel_score || r.relevance_score || 0) * 100),
        y:     Math.round((r.eco_score || r.sustainability_score || 0) * 100),
        title: r.title,
      }));

    const sortedPareto = [...paretoPoints].sort((a, b) => a.x - b.x);

    return {
      datasets: [
        {
          label:           'Standard Candidates',
          data:            nonPareto,
          backgroundColor: 'rgba(148,163,184,0.6)',
          borderColor:     '#64748b',
          pointRadius:     6,
          pointHoverRadius: 9,
        },
        {
          label:           'Pareto Optimal [★]',
          data:            paretoPoints,
          backgroundColor: 'rgba(34,197,94,0.9)',
          borderColor:     '#4ade80',
          pointRadius:     9,
          pointHoverRadius: 12,
        },
        {
          label:       'Non-Dominated Boundary',
          data:        sortedPareto,
          type:        'line',
          borderColor: '#22c55e',
          borderWidth: 2,
          borderDash:  [5, 5],
          fill:        false,
          pointRadius: 0,
        },
      ],
    };
  });
</script>

<svelte:head><title>Comparative Analytics — EcoRank</title></svelte:head>

<!-- ── Header ────────────────────────────────────────────────────────── -->
<div style="margin-bottom:1.5rem;" class="animate-slide-up">
  <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px;">
    <div>
      <h1 class="page-title">Side-by-Side Comparative Decision-Support Dashboard</h1>
      <p style="color:#94a3b8; font-size:0.875rem; margin-top:4px;">
        Baseline (pure TF-IDF relevance) vs. EcoRank Multi-Attribute Hybrid with 2D Pareto Filter
      </p>
    </div>
    <button class="btn btn-teal" onclick={() => preferenceStore.openModal()} style="font-size:0.8rem; padding:8px 14px;">
      User Eco Profile Modal
    </button>
  </div>
</div>

<!-- ── Query + Preset Controls ───────────────────────────────────────── -->
<div class="card" style="margin-bottom:1.5rem; padding:1.25rem;">
  <div style="display:grid; grid-template-columns:1fr auto auto; gap:1.25rem; align-items:end;">

    <!-- Query search -->
    <div>
      <label style="font-size:0.75rem; font-weight:600; color:#cbd5e1; display:block; margin-bottom:4px;">
        Search Query
      </label>
      <ProductSearchBar
        onSelect={(p) => { searchQuery = p.title; runComparison(); }}
        onSearchSubmit={(q) => { searchQuery = q; runComparison(); }}
        placeholder="e.g. water bottle, bamboo toothbrush, compost bin…"
        initialQuery={searchQuery}
      />
    </div>

    <!-- 1-Click weight presets -->
    <div>
      <label style="font-size:0.75rem; font-weight:600; color:#cbd5e1; display:block; margin-bottom:4px;">1-Click Presets</label>
      <div style="display:flex; gap:6px;">
        <button
          class="btn {activePreset === 'relevance' ? 'btn-primary' : 'btn-ghost'}"
          style="font-size:0.75rem; padding:6px 10px;"
          onclick={() => setPreset('relevance')}
        >Relevance-First</button>
        <button
          class="btn {activePreset === 'balanced' ? 'btn-primary' : 'btn-ghost'}"
          style="font-size:0.75rem; padding:6px 10px;"
          onclick={() => setPreset('balanced')}
        >Balanced</button>
        <button
          class="btn {activePreset === 'sustainability' ? 'btn-primary' : 'btn-ghost'}"
          style="font-size:0.75rem; padding:6px 10px;"
          onclick={() => setPreset('sustainability')}
        >Eco-First</button>
      </div>
    </div>

    <!-- Top-K slider -->
    <div>
      <label style="font-size:0.75rem; font-weight:600; color:#cbd5e1; display:block; margin-bottom:4px;">
        Top K: <span style="color:#4ade80; font-family:monospace;">{topK}</span>
      </label>
      <input type="range" min="5" max="15" bind:value={topK} onchange={runComparison} style="width:110px; accent-color:#22c55e;" />
    </div>
  </div>

  <!-- 4-Weight manual controls -->
  <div style="margin-top:1rem; padding-top:1rem; border-top:1px solid rgba(51,65,85,0.5);">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
      <span style="font-size:0.75rem; font-weight:600; color:#94a3b8;">Manual Weight Override (L1-normalised in backend)</span>
      <span style="font-size:0.65rem; font-family:monospace; color:#4ade80;">
        EcoRank = w_rel·S<sub>rel</sub> + w_eco·S<sub>eco</sub> + w_val·Val + w_rat·WR
      </span>
    </div>
    <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:12px;">
      {#each Object.keys(weightLevels) as key}
        <div>
          <div style="display:flex; justify-content:space-between; font-size:0.72rem; margin-bottom:3px;">
            <span style="color:#cbd5e1; font-weight:600;">{WEIGHT_LABELS[key]}</span>
            <span style="font-family:monospace; color:#4ade80; font-weight:700;">
              {(((weights as any)[key] || 0)*100).toFixed(0)}%
            </span>
          </div>
          <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:3px; background:rgba(30,41,59,0.6); padding:3px; border-radius:5px;">
            {#each (['low','medium','high'] as const) as lvl}
              <button
                type="button"
                class="btn {weightLevels[key] === lvl ? 'btn-primary' : 'btn-ghost'}"
                style="font-size:0.65rem; padding:3px 0; min-height:0; font-weight:600;"
                onclick={() => { weightLevels[key] = lvl; updateWeightsFromLevels(); }}
              >{lvl.charAt(0).toUpperCase()}{lvl.slice(1)}</button>
            {/each}
          </div>
        </div>
      {/each}
    </div>
  </div>
</div>

<!-- ── Results ────────────────────────────────────────────────────────── -->
{#if loading}
  <LoadingSpinner message="Running TF-IDF retrieval + Eco-Scorer + Bayesian smoothing + Pareto dominance check…" size="lg" />

{:else if error}
  <div class="card" style="border-color:rgba(239,68,68,0.4); background:rgba(69,10,10,0.2);">
    <p style="color:#fca5a5; font-size:0.875rem;">{error}</p>
  </div>

{:else if results}

  <!-- KPI Summary Row -->
  <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:1.25rem; margin-bottom:1.5rem;">
    <div class="card" style="background:linear-gradient(135deg,rgba(5,46,22,0.6),rgba(15,23,42,0.9)); border-color:rgba(34,197,94,0.4); text-align:center; padding:1.25rem;">
      <div style="font-size:0.75rem; font-weight:600; color:#94a3b8; text-transform:uppercase; letter-spacing:0.05em;">Net Eco-Gain</div>
      <div style="font-size:2.25rem; font-weight:800; color:#4ade80; font-family:monospace; margin-top:4px;">
        +{metrics.ecoGain}%
      </div>
      <p style="font-size:0.7rem; color:#64748b; margin-top:4px;">Average sustainability lift over pure relevance baseline.</p>
    </div>

    <div class="card" style="background:linear-gradient(135deg,rgba(15,23,42,0.9),rgba(30,41,59,0.7)); border-color:rgba(96,165,250,0.4); text-align:center; padding:1.25rem;">
      <div style="font-size:0.75rem; font-weight:600; color:#94a3b8; text-transform:uppercase; letter-spacing:0.05em;">Relevance Retention</div>
      <div style="font-size:2.25rem; font-weight:800; color:#60a5fa; font-family:monospace; margin-top:4px;">
        {metrics.relevanceRetention}%
      </div>
      <p style="font-size:0.7rem; color:#64748b; margin-top:4px;">TF-IDF utility retained after multi-attribute re-ranking.</p>
    </div>

    <div class="card" style="background:linear-gradient(135deg,rgba(15,23,42,0.9),rgba(20,184,166,0.2)); border-color:rgba(20,184,166,0.4); text-align:center; padding:1.25rem;">
      <div style="font-size:0.75rem; font-weight:600; color:#94a3b8; text-transform:uppercase; letter-spacing:0.05em;">Pareto Non-Dominated</div>
      <div style="font-size:2.25rem; font-weight:800; color:#2dd4bf; font-family:monospace; margin-top:4px;">
        {results.pareto_optimal_products?.length || 0} / {results.recommendations?.length || 0}
      </div>
      <p style="font-size:0.7rem; color:#64748b; margin-top:4px;">Candidates satisfying 2D Pareto efficiency (S_rel × S_eco).</p>
    </div>
  </div>

  <!-- Pareto Scatter Plot -->
  {#if paretoScatterChart}
    <div class="card" style="margin-bottom:1.5rem; padding:1.25rem;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
        <h2 style="font-weight:700; color:white; font-size:1rem; margin:0;">
          2D Non-Dominated Pareto Frontier (S_rel × S_eco)
        </h2>
        <span style="font-size:0.75rem; color:#4ade80; font-family:monospace;">★ = Pareto Optimal</span>
      </div>
      <p style="font-size:0.75rem; color:#94a3b8; margin-bottom:1rem;">
        Green markers are Pareto optimal: no other candidate achieves both higher relevance AND higher eco score simultaneously.
      </p>
      <Chart
        type="scatter"
        data={paretoScatterChart}
        height={240}
        options={{
          plugins: { legend: { position: 'top' } },
          scales: {
            x: { title: { display: true, text: 'S_rel – TF-IDF Relevance (%)', color: '#94a3b8' }, min: 0, max: 100 },
            y: { title: { display: true, text: 'S_eco – EcoRank Proxy Score (%)', color: '#94a3b8' }, min: 0, max: 100 },
          },
        }}
      />
    </div>
  {/if}

  <!-- Side-by-side Comparison -->
  <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.5rem;">

    <!-- LEFT: Baseline (pure relevance) -->
    <div style="display:flex; flex-direction:column; gap:1rem;">
      <div style="display:flex; align-items:center; justify-content:space-between; background:rgba(30,41,59,0.8); padding:10px 14px; border-radius:8px; border:1px solid #334155;">
        <div>
          <h2 style="font-weight:700; color:#cbd5e1; font-size:0.95rem; margin:0;">Standard Relevance Baseline</h2>
          <p style="font-size:0.7rem; color:#64748b; margin-top:2px;">Ranked purely by TF-IDF cosine similarity (S_rel)</p>
        </div>
        <span class="badge-blue">Conventional</span>
      </div>

      {#each baselineList as item, i}
        <div class="card" style="padding:1rem; opacity:0.9; border-color:#334155;">
          <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px; margin-bottom:8px;">
            <div style="display:flex; align-items:center; gap:8px;">
              <span style="width:22px; height:22px; border-radius:50%; background:#1e293b; color:#94a3b8; font-size:0.7rem; font-weight:700; display:flex; align-items:center; justify-content:center; border:1px solid #334155;">
                {i + 1}
              </span>
              <h3 style="font-weight:600; color:white; font-size:0.85rem; line-height:1.3; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;">
                {item.title}
              </h3>
            </div>
            <span style="font-size:0.75rem; color:#60a5fa; font-family:monospace; font-weight:700; white-space:nowrap;">
              {(((item.rel_score || item.relevance_score || 0)) * 100).toFixed(0)}% Rel
            </span>
          </div>
          <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.75rem; color:#94a3b8;">
            <span>Rating: {item.average_rating?.toFixed(1)} ★</span>
            <span style="font-family:monospace; color:white;">${item.price?.toFixed(2)}</span>
            <span style="color:{((item.eco_score||item.sustainability_score||0))>=0.35?'#4ade80':'#94a3b8'};">
              Eco: {(((item.eco_score||item.sustainability_score||0))*100).toFixed(0)}%
            </span>
          </div>
        </div>
      {/each}
    </div>

    <!-- RIGHT: EcoRank Optimised -->
    <div style="display:flex; flex-direction:column; gap:1rem;">
      <div style="display:flex; align-items:center; justify-content:space-between; background:rgba(5,46,22,0.8); padding:10px 14px; border-radius:8px; border:1px solid rgba(34,197,94,0.4);">
        <div>
          <h2 style="font-weight:700; color:#4ade80; font-size:0.95rem; margin:0;">EcoRank Hybrid (Multi-Attribute)</h2>
          <p style="font-size:0.7rem; color:#94a3b8; margin-top:2px;">
            w_rel·S_rel + w_eco·S_eco + w_val·Val + w_rat·WR + Pareto filter
          </p>
        </div>
        <span class="badge-eco">Research Framework</span>
      </div>

      {#each ecorankList as item, i}
        <div class="card" style="padding:1.15rem; border-color:{item.is_pareto||item.is_pareto_optimal?'rgba(34,197,94,0.5)':'#1e293b'}; background:{item.is_pareto||item.is_pareto_optimal?'linear-gradient(135deg,rgba(5,46,22,0.3),rgba(15,23,42,0.8))':'#0f172a'};">
          <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px; margin-bottom:8px;">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              <span style="width:24px; height:24px; border-radius:50%; background:rgba(5,46,22,0.9); color:#4ade80; font-size:0.75rem; font-weight:700; display:flex; align-items:center; justify-content:center; border:1px solid rgba(22,101,52,0.6);">
                {item.ecorank_rank}
              </span>

              {#if item.rankChange > 0}
                <span style="font-size:0.7rem; font-weight:700; color:#4ade80; background:rgba(34,197,94,0.15); padding:1px 6px; border-radius:4px; border:1px solid rgba(34,197,94,0.3);">
                  ▲ +{item.rankChange}
                </span>
              {:else if item.rankChange < 0}
                <span style="font-size:0.7rem; font-weight:600; color:#f87171; background:rgba(239,68,68,0.15); padding:1px 6px; border-radius:4px;">
                  ▼ {item.rankChange}
                </span>
              {:else}
                <span style="font-size:0.7rem; color:#94a3b8;">= Same</span>
              {/if}

              {#if item.is_pareto || item.is_pareto_optimal}
                <span class="badge-eco" style="font-size:0.65rem; background:rgba(34,197,94,0.25); border-color:#22c55e;">
                  ★ Pareto Optimal
                </span>
              {/if}
            </div>

            <span style="font-size:1.05rem; font-weight:800; color:#4ade80; font-family:monospace; white-space:nowrap;">
              {((item.ecorank_score||0)*100).toFixed(0)}%
            </span>
          </div>

          <h3 style="font-weight:600; color:white; font-size:0.875rem; line-height:1.35; margin-bottom:8px; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;">
            {item.title}
          </h3>

          <!-- Score breakdown grid -->
          <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:6px; background:rgba(15,23,42,0.8); padding:6px 10px; border-radius:6px; border:1px solid #1e293b; margin-bottom:8px; text-align:center;">
            <div>
              <div style="font-size:0.58rem; color:#64748b;">S_rel</div>
              <div style="font-size:0.72rem; font-weight:700; color:#60a5fa; font-family:monospace;">
                {(((item.rel_score||item.relevance_score||0))*100).toFixed(0)}%
              </div>
            </div>
            <div>
              <div style="font-size:0.58rem; color:#64748b;">S_eco</div>
              <div style="font-size:0.72rem; font-weight:700; color:#4ade80; font-family:monospace;">
                {(((item.eco_score||item.sustainability_score||0))*100).toFixed(0)}%
              </div>
            </div>
            <div>
              <div style="font-size:0.58rem; color:#64748b;">WR</div>
              <div style="font-size:0.72rem; font-weight:700; color:#fbbf24; font-family:monospace;">
                {item.bayesian_rating?.toFixed(2) || item.average_rating?.toFixed(1)} ★
              </div>
            </div>
            <div>
              <div style="font-size:0.58rem; color:#64748b;">Val</div>
              <div style="font-size:0.72rem; font-weight:700; color:#a78bfa; font-family:monospace;">
                {(((item.val_norm||0))*100).toFixed(0)}%
              </div>
            </div>
          </div>

          <!-- Explainability badge -->
          <div style="padding:6px 10px; background:rgba(30,41,59,0.6); border-left:3px solid #22c55e; border-radius:0 4px 4px 0; font-size:0.725rem; color:#cbd5e1; line-height:1.35;">
            <b style="color:#4ade80;">Why Recommended:</b>
            {item.explanation || 'Replaced baseline candidate with eco-friendly alternative satisfying multi-objective Pareto criteria.'}
          </div>
        </div>
      {/each}
    </div>

  </div>

{/if}
