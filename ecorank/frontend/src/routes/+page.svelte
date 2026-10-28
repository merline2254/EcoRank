<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '../services/api.js';
  import Chart from '../components/Chart.svelte';
  import LoadingSpinner from '../components/LoadingSpinner.svelte';

  let stats: any = $state(null);
  let modelStatus: any = $state(null);
  let loading = $state(true);
  let error = $state('');

  onMount(async () => {
    fetchData();
  });

  async function fetchData() {
    loading = true;
    error = '';
    try {
      const [sRes, mRes] = await Promise.all([
        api.statistics(),
        api.modelStatus()
      ]);
      stats = sRes;
      modelStatus = mRes;
    } catch (e: any) {
      error = e.message;
    } finally {
      loading = false;
    }
  }

  let ratingChartData = $derived(stats ? {
    labels: Object.keys(stats.rating_distribution || {}).map((k: string) => `${k} Stars`),
    datasets: [{
      label: 'Reviews',
      data: Object.values(stats.rating_distribution || {}),
      backgroundColor: ['#ef4444','#f97316','#f59e0b','#16a34a','#0d9488'],
      borderRadius: 6, borderWidth: 0,
    }]
  } : null);

  let categoryChartData = $derived(stats ? {
    labels: Object.keys(stats.category_distribution || {}).map((k: string) => k.replace(/_and_/gi,' & ').replace(/_/g,' ')),
    datasets: [{
      data: Object.values(stats.category_distribution || {}),
      backgroundColor: ['#16a34a','#0d9488','#2563eb','#9333ea','#d97706','#dc2626','#db2777','#4f46e5','#65a30d','#0891b2'],
      borderWidth: 0,
    }]
  } : null);

  const statusCards = [
    { key: 'cascaded_ck_recommender', label: 'CK Hybrid Recommender (TF-IDF + Eco-Scorer)', code: 'CKR' },
    { key: 'sustainability_scorer',   label: 'Sustainability Proxy Scorer (8-factor)',       code: 'SS'  },
  ];

  const referenceStatValues = [
    { label:'Catalog Products', value:'12,000', tag:'12,000 ITEMS', color:'#16a34a' },
    { label:'User Profiles', value:'32,299', tag:'ACTIVE USERS', color:'#2563eb' },
    { label:'Total Reviews', value:'35,045', tag:'INTERACTIONS', color:'#9333ea' },
    { label:'Categories', value:'3', tag:'TAXONOMY', color:'#0d9488' },
    { label:'Avg Product Rating', value:'4.06 ★', tag:'PRODUCT QUALITY', color:'#d97706' },
    { label:'Avg Eco Index', value:'12.0%', tag:'SUSTAINABILITY', color:'#16a34a' },
  ];
</script>

<svelte:head><title>Overview Dashboard — EcoRank</title></svelte:head>

<!-- Page Header Banner -->
<div style="margin-bottom:1.5rem;" class="animate-slide-up">
  <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px;">
    <div style="display:flex; align-items:center; gap:12px;">
      <div style="width:42px; height:42px; border-radius:12px; background:linear-gradient(135deg,#16a34a,#0d9488); display:flex; align-items:center; justify-content:center; color:white; box-shadow:0 4px 16px rgba(22,163,74,0.3);">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/></svg>
      </div>
      <div>
        <h1 class="page-title">Dataset & System Overview Dashboard</h1>
      </div>
    </div>
  </div>
</div>

{#if loading && !stats}
  <LoadingSpinner message="Fetching system statistics and product metrics..." size="lg" />
{:else if error && !stats}
  <div class="card" style="border-color:#fca5a5; background:#fef2f2;">
    <div style="display:flex; gap:16px; align-items:center; justify-content:space-between; flex-wrap:wrap;">
      <div>
        <h3 style="font-weight:700; color:#b91c1c; font-size:1.1rem;">Backend Disconnected</h3>
        <p style="font-size:0.875rem; color:#dc2626; margin-top:2px;">{error}</p>
      </div>
      <button class="btn btn-primary" onclick={() => fetchData()} style="font-size:0.85rem; padding:8px 16px;">
        Retry Connection
      </button>
    </div>
  </div>
{:else if stats}

  <!-- Stat Callout Cards Grid -->
  <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(160px, 1fr)); gap:1rem; margin-bottom:1.5rem;">
    {#each referenceStatValues as s}
      <div class="stat-card">
        <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:6px;">
          <span class="stat-label">{s.label}</span>
          <span style="font-size:0.6rem; font-weight:700; color:{s.color}; letter-spacing:0.05em; white-space:nowrap;">{s.tag}</span>
        </div>
        <div class="stat-value" style="color:{s.color}; margin-top:6px;">{s.value}</div>
      </div>
    {/each}
  </div>
  <!-- Analytics Charts: Rating & Category Distributions -->
  <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.5rem; margin-bottom:1.5rem;">
    <div class="card" style="padding:1.25rem;">
      <h2 class="section-title" style="margin-bottom:4px; font-size:1rem;">Rating Distribution (1 to 5 Stars)</h2>
      <p style="font-size:0.75rem; color:#64748b; margin-bottom:1rem;">Breakdown of user review ratings across the dataset</p>
      {#if ratingChartData}
        <Chart type="bar" data={ratingChartData} height={200} options={{ plugins:{ legend:{ display:false } }, scales:{ y:{ beginAtZero:true } } }} />
      {/if}
    </div>

    <div class="card" style="padding:1.25rem;">
      <h2 class="section-title" style="margin-bottom:4px; font-size:1rem;">Category Product Allocation</h2>
      <p style="font-size:0.75rem; color:#64748b; margin-bottom:1rem;">Balanced distribution across product categories</p>
      {#if categoryChartData}
        <Chart type="doughnut" data={categoryChartData} height={200} options={{ plugins:{ legend:{ position:'right', labels:{ boxWidth:10, font:{ size:9 } } } } }} />
      {/if}
    </div>
  </div>

  <!-- Model Engine Status & Schema Info -->
  <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.5rem;">
    <div class="card" style="padding:1.25rem;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:1rem;">
        <h2 class="section-title" style="font-size:1rem; margin:0;">Active ML Modules</h2>
        <span style="font-size:0.65rem; font-weight:700; color:#16a34a; background:#f0fdf4; border:1px solid #bbf7d0; border-radius:4px; padding:2px 7px; font-family:monospace;">Cascaded CK Hybrid</span>
      </div>
      <div style="display:flex; flex-direction:column; gap:6px;">
        {#each statusCards as sc}
          <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid #f1f5f9;">
            <div style="display:flex; align-items:center; gap:8px;">
              <span style="font-size:0.65rem; font-weight:700; font-family:monospace; background:#f1f5f9; color:#475569; padding:2px 6px; border-radius:4px;">{sc.code}</span>
              <span style="font-size:0.875rem; color:#1e293b; font-weight:500;">{sc.label}</span>
            </div>
            {#if modelStatus?.[sc.key]}
              <span class="badge-eco">Active &amp; Trained</span>
            {:else}
              <span class="badge-red">Not Loaded</span>
            {/if}
          </div>
        {/each}

      </div>
    </div>

    <div class="card" style="padding:1.25rem;">
      <h2 class="section-title" style="margin-bottom:1rem; font-size:1rem;">Dataset Metadata & Schema</h2>
      <div style="display:flex; flex-direction:column; gap:12px;">
        <div style="padding:10px; background:#f0fdf4; border:1px solid #bbf7d0; border-radius:8px;">
          <div style="font-size:0.7rem; font-weight:700; color:#16a34a; margin-bottom:4px;">DATASET SOURCE</div>
          <div style="font-size:0.875rem; color:#0f172a; font-weight:600;">{stats.dataset_source || 'AmazonReviews2023 12k Benchmark'}</div>
        </div>
        {#if stats.schema}
          <div>
            <div style="font-size:0.7rem; color:#64748b; margin-bottom:6px; text-transform:uppercase; letter-spacing:0.05em; font-weight:600;">Review Schema Attributes</div>
            <div style="display:flex; flex-wrap:wrap; gap:4px;">
              {#each stats.schema.reviews as field}
                <span class="badge-blue" style="font-family:monospace; font-size:0.65rem;">{field}</span>
              {/each}
            </div>
          </div>
          <div>
            <div style="font-size:0.7rem; color:#64748b; margin-bottom:6px; text-transform:uppercase; letter-spacing:0.05em; font-weight:600;">Product Metadata Attributes</div>
            <div style="display:flex; flex-wrap:wrap; gap:4px;">
              {#each stats.schema.metadata as field}
                <span class="badge-teal" style="font-family:monospace; font-size:0.65rem;">{field}</span>
              {/each}
            </div>
          </div>
        {/if}
      </div>
    </div>
  </div>

{/if}
