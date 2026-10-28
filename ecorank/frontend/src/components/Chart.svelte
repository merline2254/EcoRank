<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import { browser } from '$app/environment';

  let { type = 'bar', data = {}, options = {}, height = 300 }: {
    type?: string; data?: any; options?: any; height?: number;
  } = $props();

  let canvas: HTMLCanvasElement;
  let chart: any;

  const lightDefaults: any = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { labels: { color: '#475569', font: { family: 'Inter', size: 12, weight: 600 } } },
      tooltip: {
        backgroundColor: '#ffffff', titleColor: '#0f172a',
        bodyColor: '#475569', borderColor: '#cbd5e1', borderWidth: 1,
        boxPadding: 4,
      }
    }
  };

  function buildOptions() {
    const merged = { ...lightDefaults, ...options };
    merged.plugins = { ...lightDefaults.plugins, ...(options.plugins || {}) };
    if (type === 'bar' || type === 'line') {
      merged.scales = {
        x: { ticks: { color: '#64748b', font: { weight: 500 } }, grid: { color: '#e2e8f0' }, ...(options.scales?.x || {}) },
        y: { ticks: { color: '#64748b', font: { weight: 500 } }, grid: { color: '#e2e8f0' }, ...(options.scales?.y || {}) },
        ...(options.scales || {})
      };
    } else if (type === 'scatter') {
      merged.scales = {
        x: { ticks: { color: '#64748b' }, grid: { color: '#e2e8f0' }, ...(options.scales?.x || {}) },
        y: { ticks: { color: '#64748b' }, grid: { color: '#e2e8f0' }, ...(options.scales?.y || {}) },
      };
    } else if (type === 'radar') {
      merged.scales = options.scales || {};
    }
    return merged;
  }

  onMount(async () => {
    if (!browser) return;
    const { Chart, registerables } = await import('chart.js');
    Chart.register(...registerables);
    chart = new Chart(canvas, { type: type as any, data, options: buildOptions() });
  });

  $effect(() => {
    if (chart && data) {
      chart.data = data;
      chart.update('active');
    }
  });

  onDestroy(() => { if (chart) chart.destroy(); });
</script>

<div style="position:relative; height:{height}px;">
  <canvas bind:this={canvas}></canvas>
</div>
