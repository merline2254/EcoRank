<script lang="ts">
  let { value = 0, label = '', showPct = true, colorClass = '', height = '6px' }: {
    value?: number; label?: string; showPct?: boolean; colorClass?: string; height?: string;
  } = $props();

  let pct = $derived(Math.round(Math.min(Math.max(value, 0), 1) * 100));

  function autoColor(v: number) {
    if (v >= 0.6) return 'linear-gradient(to right, #16a34a, #0d9488)';
    if (v >= 0.35) return 'linear-gradient(to right, #d97706, #f59e0b)';
    return 'linear-gradient(to right, #dc2626, #ea580c)';
  }
  let gradStyle = $derived(colorClass || autoColor(value));
</script>

<div style="width:100%;">
  {#if label || showPct}
    <div style="display:flex; justify-content:space-between; margin-bottom:4px; font-size:0.75rem;">
      {#if label}<span style="color:#64748b; font-weight:500;">{label}</span>{/if}
      {#if showPct}<span style="font-family:monospace; color:#0f172a; font-weight:700;">{pct}%</span>{/if}
    </div>
  {/if}
  <div style="width:100%; background:#e2e8f0; border-radius:9999px; height:{height};">
    <div style="
      width:{pct}%; height:{height}; border-radius:9999px;
      background:{gradStyle}; transition:width 0.7s ease-out;
    "></div>
  </div>
</div>
