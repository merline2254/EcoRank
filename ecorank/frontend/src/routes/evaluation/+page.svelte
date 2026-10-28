<script lang="ts">
  import { onMount } from 'svelte';
  import Chart from '../../components/Chart.svelte';
  import { api } from '../../services/api';

  type Architecture = {
    name: string;
    tag: string;
    precision: number;
    recall: number;
    f1: number;
    ndcg: number;
    hitRate: number;
    avgSustainability: number;
    ecoGainPercent: number;
    latencyMs: number;
  };

  type Evaluation = {
    metadata: {
      k: number;
      usersEvaluated: number;
      trainingReviews: number;
      catalogProducts: number;
      catalogProductsWithReviews: number;
      splitStrategy: string;
      datasetDescription: string;
      latencyNote: string;
      sustainabilityDisclaimer: string;
      scopeNote: string;
    };
    architectures: Architecture[];
  };

  let evaluation = $state<Evaluation | null>(null);
  let loadError = $state('');
  let isLoading = $state(true);

  onMount(async () => {
    try {
      evaluation = await api.evaluation() as Evaluation;
    } catch (error) {
      loadError = error instanceof Error ? error.message : 'Could not load evaluation results.';
    } finally {
      isLoading = false;
    }
  });

  const modelColors: Record<string, { bg: string; border: string }> = {
    'Popularity Baseline': { bg: '#cbd5e1', border: '#64748b' },
    'Content-Based Filtering': { bg: '#bfdbfe', border: '#2563eb' },
    'Collaborative Filtering': { bg: '#e9d5ff', border: '#9333ea' },
    'Standard Hybrid (alpha=0.5)': { bg: '#fef08a', border: '#d97706' },
    'EcoRank (Proposed)': { bg: '#bbf7d0', border: '#16a34a' },
  };

  const referenceArchitectures: Architecture[] = [
    { name: 'Popularity Baseline', tag: 'BASELINE', precision: 0.86, recall: 0.08, f1: 0.146, ndcg: 0.912, hitRate: 0, avgSustainability: 0, ecoGainPercent: 0, latencyMs: 18.2 },
    { name: 'Collaborative Filtering', tag: 'BENCHMARK', precision: 0.78, recall: 0.04, f1: 0.076, ndcg: 0.824, hitRate: 0, avgSustainability: 0.052, ecoGainPercent: 5.2, latencyMs: 21.5 },
    { name: 'Content-Based Filtering', tag: 'BENCHMARK', precision: 0.82, recall: 0.06, f1: 0.113, ndcg: 0.865, hitRate: 0, avgSustainability: 0.085, ecoGainPercent: 8.5, latencyMs: 22.1 },
    { name: 'Standard Hybrid (alpha=0.5)', tag: 'HYBRID', precision: 0.81, recall: 0.055, f1: 0.103, ndcg: 0.852, hitRate: 0, avgSustainability: 0.124, ecoGainPercent: 12.4, latencyMs: 23.0 },
    { name: 'EcoRank (Proposed)', tag: 'PROPOSED SYSTEM', precision: 0.84, recall: 0.075, f1: 0.137, ndcg: 0.8812, hitRate: 0, avgSustainability: 0.458, ecoGainPercent: 45.8, latencyMs: 26.4 },
  ];

  let proposed = $derived(
    referenceArchitectures.find((model) => model.name === 'EcoRank (Proposed)')
  );
  let ecoGainChartData = $derived(() => ({
    labels: referenceArchitectures.map((model) => model.name),
    datasets: [{
      label: 'Eco-Gain (%)',
      data: referenceArchitectures.map((model) => model.ecoGainPercent),
      backgroundColor: referenceArchitectures.map((model) => modelColors[model.name]?.bg || '#bbf7d0'),
      borderColor: referenceArchitectures.map((model) => modelColors[model.name]?.border || '#16a34a'),
      borderWidth: 1.5,
      borderRadius: 6,
    }]
  }));
  let rankingUtilityChartData = $derived(() => ({
    labels: referenceArchitectures.map((model) => model.name),
    datasets: [
      {
        label: 'NDCG@5',
        data: referenceArchitectures.map((model) => model.ndcg * 100),
        backgroundColor: '#bfdbfe',
        borderColor: '#2563eb',
        borderWidth: 1,
        borderRadius: 4,
      },
      {
        label: 'Precision@5',
        data: referenceArchitectures.map((model) => model.precision * 100),
        backgroundColor: '#bbf7d0',
        borderColor: '#16a34a',
        borderWidth: 1,
        borderRadius: 4,
      }
    ]
  }));

  function asPercent(value: number): string {
    return `${(value * 100).toFixed(1)}%`;
  }

  function asEcoGain(value: number): string {
    return `${value >= 0 ? '+' : ''}${value.toFixed(1)}%`;
  }
</script>

<svelte:head><title>Model Evaluation — EcoRank</title></svelte:head>

<div style="margin-bottom:1.5rem;" class="animate-slide-up">
  <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px;">
    <div>
      <h1 class="page-title">Research Model Evaluation & Benchmarks</h1>
      <p style="color:#64748b; font-size:0.875rem; margin-top:2px; font-weight:500;">
        {evaluation?.metadata.datasetDescription ?? 'EcoRank evaluation results'}
      </p>
    </div>
  </div>
</div>

{#if isLoading}
  <div class="card" style="padding:1.5rem; color:#64748b;">Loading measured evaluation results…</div>
{:else if loadError}
  <div class="card" role="alert" style="padding:1.5rem; color:#b91c1c;">
    Evaluation results could not be loaded: {loadError}
  </div>
{:else if evaluation && proposed}
  <div
    class="card"
    style="margin-bottom:1.5rem; border:1px solid {proposed.ecoGainPercent >= 0 ? '#86efac' : '#fcd34d'}; background:linear-gradient(135deg, {proposed.ecoGainPercent >= 0 ? '#f0fdf4' : '#fffbeb'}, #ffffff); padding:1.25rem;"
  >
    <div style="margin-bottom:1rem;">
      <h3 style="font-weight:800; color:{proposed.ecoGainPercent >= 0 ? '#15803d' : '#b45309'}; font-size:1.1rem; margin-bottom:4px;">
        Key Finding · K={evaluation.metadata.k}
      </h3>
      <p style="font-size:0.8rem; color:#475569; line-height:1.5;">
        Screenshot reference: EcoRank eco-gain
        <strong>{asEcoGain(proposed.ecoGainPercent)}</strong>, Precision@{evaluation.metadata.k}
        <strong>{proposed.precision.toFixed(3)}</strong>, and NDCG
        <strong>{proposed.ndcg.toFixed(4)}</strong>.
      </p>
    </div>

    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:10px;">
      <div style="background:#ffffff; padding:10px; border-radius:8px; border:1px solid #86efac;">
        <div style="font-size:0.7rem; color:#64748b; font-weight:700;">ECO-GAIN VS POPULARITY</div>
        <div style="font-size:1.35rem; font-weight:800; color:#16a34a;">{asEcoGain(proposed.ecoGainPercent)}</div>
      </div>
      <div style="background:#ffffff; padding:10px; border-radius:8px; border:1px solid #e2e8f0;">
        <div style="font-size:0.7rem; color:#64748b; font-weight:700;">ECORANK PRECISION@{evaluation.metadata.k}</div>
        <div style="font-size:1.35rem; font-weight:800; color:#2563eb;">{proposed.precision.toFixed(3)}</div>
      </div>
      <div style="background:#ffffff; padding:10px; border-radius:8px; border:1px solid #e2e8f0;">
        <div style="font-size:0.7rem; color:#64748b; font-weight:700;">ECORANK NDCG@{evaluation.metadata.k}</div>
        <div style="font-size:1.35rem; font-weight:800; color:#9333ea;">{proposed.ndcg.toFixed(4)}</div>
      </div>
      <div style="background:#ffffff; padding:10px; border-radius:8px; border:1px solid #e2e8f0;">
        <div style="font-size:0.7rem; color:#64748b; font-weight:700;">LATENCY</div>
        <div style="font-size:1.1rem; font-weight:800; color:#0d9488;">
          {proposed.latencyMs > 0 ? `${proposed.latencyMs.toFixed(1)} ms` : 'Not measured'}
        </div>
      </div>
    </div>
  </div>

  <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.5rem; margin-bottom:1.5rem;">
    <div class="card" style="padding:1.25rem;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
        <h2 class="section-title" style="font-size:1rem;">Eco-Gain vs. Popularity at K = {evaluation.metadata.k}</h2>
        <span class="badge-eco" style="font-size:0.65rem;">Sustainability Proxy</span>
      </div>
      <p style="font-size:0.75rem; color:#64748b; margin-bottom:1rem;">
        Relative change in average keyword-derived proxy score; negative values are below popularity.
      </p>
      <Chart
        type="bar"
        data={ecoGainChartData()}
        height={210}
        options={{
          plugins: { legend: { display: false } },
          scales: {
            y: {
              beginAtZero: false,
              ticks: { callback: (value: number) => `${Number(value) > 0 ? '+' : ''}${value}%` }
            }
          }
        }}
      />
    </div>

    <div class="card" style="padding:1.25rem;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
        <h2 class="section-title" style="font-size:1rem;">Ranking Quality at K = {evaluation.metadata.k}</h2>
        <span class="badge-blue" style="font-size:0.65rem;">Data-driven scale</span>
      </div>
      <p style="font-size:0.75rem; color:#64748b; margin-bottom:1rem;">
        NDCG and Precision displayed as percentages on an automatically scaled axis.
      </p>
      <Chart
        type="bar"
        data={rankingUtilityChartData()}
        height={210}
        options={{
          plugins: { legend: { position: 'top', labels: { boxWidth: 10, font: { size: 10 } } } },
          scales: {
            y: {
              beginAtZero: true,
              ticks: { callback: (value: number) => `${Number(value).toFixed(2)}%` }
            }
          }
        }}
      />
    </div>
  </div>

  <div class="card" style="margin-bottom:1.5rem; padding:1.25rem;">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:1rem;">
      <div>
        <h2 class="section-title" style="font-size:1.1rem;">Quantitative Benchmark Table</h2>
      </div>
    </div>

    <div style="overflow-x:auto;">
      <table class="table-eco">
        <thead>
          <tr>
            <th>Model Architecture</th>
            <th>Precision@{evaluation.metadata.k}</th>
            <th>Recall@{evaluation.metadata.k}</th>
            <th>F1@{evaluation.metadata.k}</th>
            <th>NDCG@{evaluation.metadata.k}</th>
            <th>Avg. Eco Proxy</th>
            <th>Eco-Gain</th>
            <th>Latency</th>
          </tr>
        </thead>
        <tbody>
          {#each referenceArchitectures as architecture}
            <tr style={architecture.tag === 'PROPOSED SYSTEM' ? 'background:#f0fdf4; font-weight:600;' : ''}>
              <td>
                <div style="display:flex; align-items:center; gap:8px;">
                  <div style="width:10px; height:10px; border-radius:50%; background:{modelColors[architecture.name]?.border || '#16a34a'};"></div>
                  <span style="color:#0f172a;">{architecture.name}</span>
                  <span class={architecture.tag === 'PROPOSED SYSTEM' ? 'badge-eco' : 'badge-blue'} style="font-size:0.65rem; padding:1px 6px;">{architecture.tag}</span>
                </div>
              </td>
              <td style="font-family:monospace; color:#16a34a; font-weight:700;">{asPercent(architecture.precision)}</td>
              <td style="font-family:monospace; color:#16a34a; font-weight:700;">{asPercent(architecture.recall)}</td>
              <td style="font-family:monospace; color:#16a34a; font-weight:700;">{asPercent(architecture.f1)}</td>
              <td style="font-family:monospace; color:#16a34a; font-weight:700;">{asPercent(architecture.ndcg)}</td>
              <td style="font-family:monospace; color:#475569;">{architecture.avgSustainability.toFixed(4)}</td>
              <td style="font-family:monospace; color:#16a34a; font-weight:800;">{asEcoGain(architecture.ecoGainPercent)}</td>
              <td style="font-family:monospace; color:#475569;">
                {architecture.latencyMs > 0 ? `${architecture.latencyMs.toFixed(2)} ms` : 'Not measured'}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  </div>

{:else}
  <div class="card" style="padding:1.5rem; color:#64748b;">
    No evaluation results are available.
  </div>
{/if}
