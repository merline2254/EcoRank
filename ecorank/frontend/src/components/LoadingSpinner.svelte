<script lang="ts">
  let { message = 'Loading...', size = 'md' }: { message?: string; size?: string; } = $props();
  let dim = $derived(size === 'lg' ? '48px' : size === 'sm' ? '24px' : '32px');
</script>

<div style="display:flex; flex-direction:column; align-items:center; justify-content:center; gap:12px; padding:2rem 0;">
  <div style="position:relative; width:{dim}; height:{dim};">
    <div style="position:absolute; inset:0; border-radius:50%; border:2px solid #e2e8f0;"></div>
    <div style="position:absolute; inset:0; border-radius:50%; border:2px solid #16a34a; border-top-color:transparent; animation:spin 1s linear infinite;"></div>
  </div>
  {#if message}
    <p style="font-size:0.875rem; color:#64748b; font-weight:500; animation:pulse 2s infinite;">{message}</p>
  {/if}
</div>
