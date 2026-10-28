<script lang="ts">
  let { product, rank = null, compact = false, showHybridScore = true }: {
    product: any; rank?: number | null; compact?: boolean; showHybridScore?: boolean;
  } = $props();

  function scoreColor(v: number) {
    if (v >= 0.6) return '#16a34a';
    if (v >= 0.35) return '#d97706';
    return '#dc2626';
  }
  function fmt(v: any) { return typeof v === 'number' ? (v * 100).toFixed(0) + '%' : '—'; }
  function fmtRating(v: any) { return typeof v === 'number' ? v.toFixed(1) : '—'; }
  function bar(v: number) { return Math.round(Math.min(Math.max(v || 0, 0), 1) * 100); }

  let isEco = $derived((product?.sustainability_score || 0) >= 0.35);
</script>

<div class="card" style="padding:{compact ? '1rem' : '1.25rem'}; border-color:{product?.is_pareto_optimal ? '#86efac' : isEco ? '#bbf7d0' : '#e2e8f0'}; background:#ffffff; transition:all 0.25s ease; cursor:default; box-shadow:0 2px 8px rgba(0,0,0,0.03);">
  <!-- Header -->
  <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:12px; margin-bottom:12px;">
    <div style="flex:1; min-width:0;">
      <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-bottom:6px;">
        {#if rank !== null}
          <span style="width:24px; height:24px; border-radius:50%; background:#dcfce7; color:#15803d; font-size:0.75rem; font-weight:800; display:flex; align-items:center; justify-content:center; border:1px solid #86efac;">{rank}</span>
        {/if}

        {#if isEco}
          <span style="display:inline-flex; align-items:center; font-size:0.7rem; font-weight:700; background:#dcfce7; color:#15803d; border:1px solid #86efac; padding:2px 8px; border-radius:9999px;">
            Eco Alternative
          </span>
        {:else}
          <span style="display:inline-flex; align-items:center; font-size:0.7rem; font-weight:600; background:#f1f5f9; color:#64748b; border:1px solid #cbd5e1; padding:2px 8px; border-radius:9999px;">
            Conventional
          </span>
        {/if}

        {#if product?.is_pareto_optimal}
          <span class="badge-eco" style="background: #dcfce7; border-color: #22c55e; color: #15803d; font-weight: 700;">
            Pareto Optimal
          </span>
        {/if}
        <span class="badge-blue">{(product?.main_category || 'Unknown').replace(/_/g,' ')}</span>
      </div>
      <h3 style="font-weight:700; color:#0f172a; font-size:0.9rem; line-height:1.4; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;">
        {product?.title || 'Unknown Product'}
      </h3>
    </div>

    <!-- Scores Comparison Badge -->
    <div style="flex-shrink:0; display:flex; gap:12px; align-items:center; background:#f8fafc; padding:6px 12px; border-radius:8px; border:1px solid #e2e8f0;">
      {#if showHybridScore}
        <div style="text-align:center;">
          <div style="font-size:0.65rem; color:#64748b; text-transform:uppercase; font-weight:600;">Hybrid</div>
          <div style="font-size:0.9rem; font-weight:700; color:#4f46e5; font-family:monospace;">
            {fmt(product?.hybrid_score ?? product?.relevance_score ?? 0)}
          </div>
        </div>
        <div style="width:1px; height:24px; background:#cbd5e1;"></div>
      {/if}
      <div style="text-align:center;">
        <div style="font-size:0.65rem; color:#16a34a; text-transform:uppercase; font-weight:800;">EcoRank</div>
        <div style="font-size:1.1rem; font-weight:800; color:{scoreColor(product?.ecorank_score || 0)}; font-family:monospace;">
          {fmt(product?.ecorank_score)}
        </div>
      </div>
    </div>
  </div>

  <!-- Score Grid -->
  <div style="display:grid; grid-template-columns:{showHybridScore ? '1fr 1fr' : '1fr'}; gap:8px 16px; margin-bottom:10px;">
    {#if showHybridScore}
      {@const hybridScore = product?.hybrid_score ?? product?.relevance_score ?? 0}
      <div>
        <div style="display:flex; justify-content:space-between; font-size:0.7rem; margin-bottom:3px;">
          <span style="color:#64748b; font-weight:500;">Hybrid Score (CB+CF)</span>
          <span style="font-family:monospace; font-weight:700; color:{scoreColor(hybridScore)};">{fmt(hybridScore)}</span>
        </div>
        <div style="height:5px; background:#e2e8f0; border-radius:9999px;">
          <div style="width:{bar(hybridScore)}%; height:5px; border-radius:9999px; background:linear-gradient(to right,#3b82f6,#6366f1); transition:width 0.7s;"></div>
        </div>
      </div>
    {/if}
    <div>
      <div style="display:flex; justify-content:space-between; font-size:0.7rem; margin-bottom:3px;">
        <span style="color:#64748b; font-weight:500;">Eco Proxy Score</span>
        <span style="font-family:monospace; font-weight:700; color:{scoreColor(product?.sustainability_score ?? 0)};">{fmt(product?.sustainability_score ?? 0)}</span>
      </div>
      <div style="height:5px; background:#e2e8f0; border-radius:9999px;">
        <div style="width:{bar(product?.sustainability_score ?? 0)}%; height:5px; border-radius:9999px; background:linear-gradient(to right,#16a34a,#0d9488); transition:width 0.7s;"></div>
      </div>
    </div>
  </div>

  <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.75rem; color:#475569; margin-bottom:8px;">
    <span style="color:#d97706; font-weight:600;">Rating: {fmtRating(product?.average_rating)} / 5 ({product?.rating_number || 0} reviews)</span>
    {#if product?.price > 0}
      <span style="color:#0f172a; font-family:monospace; font-weight:700;">${product?.price?.toFixed(2)}</span>
    {/if}
  </div>

  <!-- Explanation Badge -->
  {#if product?.explanation}
    <div style="border-top:1px solid #e2e8f0; padding-top:8px; margin-top:6px;">
      <div style="display:inline-flex; align-items:center; gap:6px; background:#f0fdf4; border:1px solid #bbf7d0; padding:4px 10px; border-radius:6px; font-size:0.75rem; color:#14532d;">
        <span style="color:#16a34a; font-weight:700;">Note:</span>
        <span>{product.explanation.replace('Recommended because of: ', '')}</span>
      </div>
    </div>
  {/if}
</div>
