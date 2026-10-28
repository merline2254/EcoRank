<script lang="ts">
  import { page } from '$app/stores';
  import { preferenceStore } from '../lib/preferenceStore.js';

  const navItems = [
    {
      href: '/',
      label: 'Dashboard',
      tag: 'Overview',
      svg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/></svg>`
    },
    {
      href: '/recommend',
      label: 'Recommendations',
      tag: 'Live Engine',
      svg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`
    },
    {
      href: '/products',
      label: 'Product Catalog',
      tag: '12k Items',
      svg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m7.5 4.27 9 5.15"/><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>`
    },
    {
      href: '/evaluation',
      label: 'Model Evaluation',
      tag: 'Benchmarks',
      svg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>`
    }
  ];

  let currentPath = $state('');
  $effect(() => { currentPath = $page.url.pathname; });
</script>

<aside style="
  position:fixed; left:0; top:0; height:100%; width:256px;
  background:#ffffff; border-right:1px solid #e2e8f0;
  display:flex; flex-direction:column; z-index:30;
  box-shadow: 2px 0 12px rgba(0, 0, 0, 0.03);
">
  <!-- Logo -->
  <div style="padding:1.25rem; border-bottom:1px solid #e2e8f0;">
    <a href="/" style="display:flex; align-items:center; gap:0.75rem; text-decoration:none;">
      <div style="
        width:38px; height:38px; border-radius:10px;
        background:linear-gradient(135deg,#16a34a,#0d9488);
        display:flex; align-items:center; justify-content:center;
        color:white; box-shadow:0 4px 12px rgba(22,163,74,0.3);
      ">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.4 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/>
          <path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/>
        </svg>
      </div>
      <div>
        <div style="font-weight:800; color:#0f172a; font-size:1.1rem; line-height:1.2; letter-spacing:-0.02em;">EcoRank</div>
        <div style="font-size:0.725rem; color:#64748b; font-weight:500;">Sustainable AI Framework</div>
      </div>
    </a>
  </div>

  <!-- Nav -->
  <nav style="flex:1; padding:0.875rem 0.75rem; overflow-y:auto; display:flex; flex-direction:column; gap:6px;">
    {#each navItems as item}
      <a
        href={item.href}
        class="sidebar-link {currentPath === item.href ? 'active' : ''}"
      >
        <span style="display:inline-flex; align-items:center;">{@html item.svg}</span>
        <span>{item.label}</span>
      </a>
    {/each}

    <div style="margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #e2e8f0;">
      <button
        onclick={() => preferenceStore.openModal()}
        class="sidebar-link"
        style="color: #15803d; background: #f0fdf4; border: 1px dashed #86efac; font-weight:600;"
      >
        <span style="display:inline-flex; align-items:center;">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a10 10 0 1 0 10 10H12V2z"/><path d="M12 12 2.1 12a10 10 0 0 0 9.9 10V12z"/></svg>
        </span>
        <span>Eco-Preferences</span>
      </button>
    </div>
  </nav>

</aside>
