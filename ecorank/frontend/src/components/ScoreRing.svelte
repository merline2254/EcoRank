<script lang="ts">
  let { value = 0, label = '', size = 80, color = 'auto' }: {
    value?: number; label?: string; size?: number; color?: string;
  } = $props();

  let radius = $derived((size / 2) - 8);
  let circumference = $derived(2 * Math.PI * radius);
  let dashOffset = $derived(circumference * (1 - Math.min(Math.max(value, 0), 1)));
  let pct = $derived(Math.round(value * 100));

  function getColor(v: number) {
    if (v >= 0.6) return '#16a34a';
    if (v >= 0.35) return '#d97706';
    return '#dc2626';
  }
  let fillColor = $derived(color === 'auto' ? getColor(value) : color);
</script>

<div style="display:flex; flex-direction:column; align-items:center; gap:4px;">
  <svg width={size} height={size} viewBox="0 0 {size} {size}" style="transform:rotate(-90deg)">
    <circle cx={size/2} cy={size/2} r={radius} fill="none" stroke="#e2e8f0" stroke-width="6"/>
    <circle
      cx={size/2} cy={size/2} r={radius}
      fill="none" stroke={fillColor} stroke-width="6"
      stroke-linecap="round"
      stroke-dasharray={circumference}
      stroke-dashoffset={dashOffset}
      style="transition:stroke-dashoffset 0.7s ease-out;"
    />
    <text
      x={size/2} y={size/2}
      text-anchor="middle" dominant-baseline="central"
      fill="#0f172a" font-size={size * 0.18} font-weight="700"
      transform="rotate(90, {size/2}, {size/2})"
    >{pct}%</text>
  </svg>
  {#if label}
    <span style="font-size:0.7rem; color:#64748b; text-align:center; font-weight:600;">{label}</span>
  {/if}
</div>
