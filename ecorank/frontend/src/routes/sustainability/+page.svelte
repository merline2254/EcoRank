<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '../../services/api.js';
  import LoadingSpinner from '../../components/LoadingSpinner.svelte';
  import ProgressBar from '../../components/ProgressBar.svelte';
  import Chart from '../../components/Chart.svelte';

  let analysis: any = $state(null);
  let loading = $state(true);
  let error = $state('');

  onMount(async () => {
    try { analysis = await api.sustainabilityAnalysis(); }
    catch (e: any) { error = e.message; }
    loading = false;
  });

  let catChartData = $derived(analysis ? {
    labels: Object.keys(analysis.category_sustainability||{}).map((k: string) => k.replace(/_and_/gi,' & ').replace(/_/g,' ')),
    datasets: [{
      label: 'Avg Proxy Score (%)',
      data: Object.values(analysis.category_sustainability||{}).map((v: any) => (v*100).toFixed(1)),
      backgroundColor: 'rgba(34,197,94,0.6)', borderColor: '#22c55e', borderWidth:1, borderRadius:5,
    }]
  } : null);
</script>

<svelte:head><title>Sustainability — EcoRank</title></svelte:head>

<div style="margin-bottom:1.5rem;" class="animate-slide-up">
  <h1 class="page-title">Sustainability Analysis</h1>
  <p style="color:#94a3b8; font-size:0.875rem; margin-top:4px;">EcoRank Sustainability Proxy Scores — derived from AmazonReviews2023 product text</p>
  <div style="margin-top:12px; padding:12px; background:rgba(78,29,0,0.3); border:1px solid rgba(245,158,11,0.4); border-radius:8px; max-width:48rem;">
    <p style="font-size:0.875rem; color:#fcd34d;">
      <strong>Disclaimer:</strong> All scores are <strong>EcoRank Proxy Scores</strong> derived from keyword analysis of product text. They are <strong>NOT</strong> official environmental certifications, green labels, or verified ecological assessments.
    </p>
  </div>
</div>

{#if loading}
  <LoadingSpinner message="Loading sustainability analysis..." size="lg" />
{:else if error}
  <div class="card" style="border-color:rgba(153,27,27,0.4);"><p style="color:#fca5a5;">{error}</p></div>
{:else if analysis}
  <!-- Stats -->
  {#if analysis.distribution}
    <div style="display:grid; grid-template-columns:repeat(4, 1fr); gap:1rem; margin-bottom:2rem;">
      {#each [
        { label:'Mean Score', val:((analysis.distribution.mean||0)*100).toFixed(1)+'%', color:'#4ade80' },
        { label:'Max Score', val:((analysis.distribution.max||0)*100).toFixed(1)+'%', color:'#2dd4bf' },
        { label:'Median', val:((analysis.distribution.percentiles?.['50']||0)*100).toFixed(1)+'%', color:'#60a5fa' },
        { label:'Std Dev', val:((analysis.distribution.std||0)*100).toFixed(1)+'%', color:'#c084fc' },
      ] as s}
        <div class="stat-card">
          <span class="stat-label">{s.label}</span>
          <span class="stat-value" style="color:{s.color};">{s.val}</span>
        </div>
      {/each}
    </div>
  {/if}

  <!-- Category Chart -->
  <div style="display:grid; grid-template-columns:2fr 1fr; gap:1.5rem; margin-bottom:2rem;">
    <div class="card">
      <h2 class="section-title" style="margin-bottom:4px;">Category Sustainability Scores</h2>
      <p style="font-size:0.75rem; color:#64748b; margin-bottom:1rem;">Average EcoRank Proxy Score by category</p>
      {#if catChartData}
        <Chart type="bar" data={catChartData} height={280} options={{
          indexAxis:'y', plugins:{ legend:{ display:false } },
          scales:{ x:{ beginAtZero:true, max:100, ticks:{ callback:(v: number)=>v+'%' } } }
        }} />
      {/if}
    </div>

    <div class="card">
      <h2 class="section-title" style="margin-bottom:1rem; font-size:1rem;">Distribution</h2>
      {#if analysis.distribution}
        <ProgressBar value={analysis.distribution.mean||0} label="Mean Proxy Score" height="8px" />
        <div style="margin-top:1rem; font-size:0.75rem; color:#64748b;">
          <div style="display:flex; justify-content:space-between; padding:4px 0;">
            <span>Min</span><span style="color:white; font-family:monospace;">{((analysis.distribution.min||0)*100).toFixed(1)}%</span>
          </div>
          <div style="display:flex; justify-content:space-between; padding:4px 0;">
            <span>25th pct</span><span style="color:white; font-family:monospace;">{((analysis.distribution.percentiles?.['25']||0)*100).toFixed(1)}%</span>
          </div>
          <div style="display:flex; justify-content:space-between; padding:4px 0; border-left:2px solid #4ade80; padding-left:8px;">
            <span style="color:#4ade80;">Median</span><span style="color:#4ade80; font-family:monospace;">{((analysis.distribution.percentiles?.['50']||0)*100).toFixed(1)}%</span>
          </div>
          <div style="display:flex; justify-content:space-between; padding:4px 0;">
            <span>75th pct</span><span style="color:white; font-family:monospace;">{((analysis.distribution.percentiles?.['75']||0)*100).toFixed(1)}%</span>
          </div>
          <div style="display:flex; justify-content:space-between; padding:4px 0;">
            <span>Max</span><span style="color:white; font-family:monospace;">{((analysis.distribution.max||0)*100).toFixed(1)}%</span>
          </div>
        </div>
      {/if}
    </div>
  </div>

  <!-- Indicators -->
  <div class="card" style="margin-bottom:2rem;">
    <h2 class="section-title" style="margin-bottom:4px;">Sustainability Indicators ({analysis.factors_used?.length})</h2>
    <p style="font-size:0.75rem; color:#64748b; margin-bottom:1rem;">Keyword-based eco indicators used for proxy scoring</p>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px;">
      {#each Object.entries(analysis.indicator_definitions||{}) as [key, def]}
        <div style="display:flex; align-items:center; gap:10px; padding:10px; background:rgba(30,41,59,0.5); border-radius:8px;">
          <div style="width:8px; height:8px; border-radius:50%; background:#4ade80; flex-shrink:0;"></div>
          <div style="flex:1; min-width:0;">
            <div style="font-size:0.875rem; font-weight:500; color:#e2e8f0; text-transform:capitalize;">{key.replace(/_/g,' ')}</div>
            <div style="font-size:0.7rem; color:#64748b; margin-top:2px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{(def as any).description}</div>
          </div>
          <div style="font-size:0.7rem; color:#4ade80; font-family:monospace; flex-shrink:0;">w={(def as any).weight}</div>
        </div>
      {/each}
    </div>
  </div>

  <!-- Top Products -->
  {#if analysis.top_sustainable_products?.length}
    <div class="card">
      <h2 class="section-title" style="margin-bottom:4px;">Top Sustainable Products (Proxy)</h2>
      <p style="font-size:0.75rem; color:#fbbf24; margin-bottom:1rem;">Based on EcoRank Proxy Score — not official certification</p>
      <div style="overflow-x:auto;">
        <table class="table-eco">
          <thead><tr><th>#</th><th>Product</th><th>Category</th><th>Proxy Score</th><th>Rating</th></tr></thead>
          <tbody>
            {#each analysis.top_sustainable_products as p, i}
              <tr>
                <td style="color:#64748b;">{i+1}</td>
                <td style="font-weight:500; color:white; max-width:200px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{p.title}</td>
                <td style="font-size:0.75rem; color:#94a3b8;">{p.main_category?.replace(/_/g,' ')}</td>
                <td>
                  <div style="display:flex; align-items:center; gap:8px;">
                    <div style="width:80px; height:6px; background:#1e293b; border-radius:9999px;">
                      <div style="width:{(p.sustainability_score*100).toFixed(0)}%; height:6px; border-radius:9999px; background:linear-gradient(to right,#22c55e,#14b8a6);"></div>
                    </div>
                    <span style="font-family:monospace; color:#4ade80; font-size:0.875rem;">{(p.sustainability_score*100).toFixed(0)}%</span>
                  </div>
                </td>
                <td style="color:#fbbf24;">Rating: {p.average_rating?.toFixed(1)}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </div>
  {/if}
{/if}

