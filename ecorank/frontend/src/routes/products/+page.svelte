<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '../../services/api.js';
  import ProgressBar from '../../components/ProgressBar.svelte';
  import LoadingSpinner from '../../components/LoadingSpinner.svelte';

  let searchQuery = $state('');
  let selectedCategory = $state('');
  let categories: string[] = $state([]);
  let catalogProducts: any[] = $state([]);
  let searchResults: any[] = $state([]);
  let selectedProductId = $state('');
  let productDetail: any = $state(null);
  let sustainability: any = $state(null);
  let cbRecs: any[] = $state([]);
  let loading = $state(false);
  let searching = $state(false);
  let error = $state('');
  let searchHasRun = $state(false);

  const categoryChips = [
    { label: 'All Categories', value: '' },
    { label: 'Home & Kitchen', value: 'Home_and_Kitchen' },
    { label: 'Beauty & Personal Care', value: 'Beauty_and_Personal_Care' },
    { label: 'Patio, Lawn & Garden', value: 'Patio_Lawn_and_Garden' }
  ];

  function deduplicateProducts(items: any[]) {
    const seenIds = new Set<string>();
    const seenTitles = new Set<string>();
    const deduplicated = [];
    for (const item of items) {
      const id = item.product_id || item.parent_asin;
      const title = (item.title || '').trim().toLowerCase();
      if (id && !seenIds.has(id) && title && !seenTitles.has(title)) {
        seenIds.add(id);
        seenTitles.add(title);
        deduplicated.push(item);
      }
    }
    return deduplicated;
  }

  function shortenProductText(value: unknown, maxLength: number): string {
    const text = String(value ?? '').replace(/\s+/g, ' ').trim();
    if (text.length <= maxLength) return text;
    const excerpt = text.slice(0, maxLength - 1);
    const lastSpace = excerpt.lastIndexOf(' ');
    return `${excerpt.slice(0, lastSpace > 0 ? lastSpace : excerpt.length)}…`;
  }

  onMount(() => {
    api.categories().then((c) => {
      categories = (c.categories || []).filter((category: string) => category !== 'Clothing_Shoes_and_Jewelry');
    }).catch(() => {});
    loadCatalog();
  });

  async function loadCatalog() {
    searching = true;
    try {
      const res = await api.products({
        search: searchQuery.trim() || undefined,
        category: selectedCategory || undefined,
        limit: 40
      });
      const raw = deduplicateProducts(res.products || []);
      catalogProducts = raw.sort((a, b) => (b.sustainability_score || 0) - (a.sustainability_score || 0));
      searchHasRun = true;
    } catch (e: any) {
      catalogProducts = [];
      searchHasRun = true;
    }
    searching = false;
  }

  async function searchProducts() {
    if (!searchQuery.trim() && !selectedCategory) {
      searchResults = [];
      loadCatalog();
      return;
    }
    searching = true;
    try {
      const res = await api.products({
        search: searchQuery.trim() || undefined,
        category: selectedCategory || undefined,
        limit: 50
      });
      searchResults = deduplicateProducts(res.products || []);
      searchHasRun = true;
      catalogProducts = [...searchResults].sort((a, b) => (b.sustainability_score || 0) - (a.sustainability_score || 0));
    } catch {
      searchResults = [];
      searchHasRun = true;
      catalogProducts = [];
    }
    searching = false;
  }

  function selectProduct(p: any) {
    selectedProductId = p.product_id || p.parent_asin;
    searchQuery = p.title;
    searchResults = [];
    loadDetail();
  }

  function handleCategorySelect(catValue: string) {
    selectedCategory = catValue;
    searchProducts();
  }

  async function loadDetail() {
    if (!selectedProductId) return;
    loading = true; error = ''; productDetail = null; sustainability = null; cbRecs = [];
    try {
      const [pRes, sRes] = await Promise.allSettled([
        api.product(selectedProductId),
        api.sustainability(selectedProductId)
      ]);
      if (pRes.status === 'fulfilled') {
        productDetail = pRes.value;
      } else {
        throw new Error(pRes.reason?.message || 'Failed to load product details');
      }
      if (sRes.status === 'fulfilled') {
        sustainability = sRes.value;
      }
      try {
        const rr = await api.recommend({ product_id: selectedProductId, top_k: 5, alpha: 0.5 });
        cbRecs = rr.recommendations || [];
      } catch (recErr) {
        cbRecs = [];
      }
    } catch (e: any) {
      error = e.message || 'An error occurred while loading product details.';
    }
    loading = false;
  }

</script>

<svelte:head><title>Product Analysis — EcoRank</title></svelte:head>

<div style="margin-bottom:1.5rem;" class="animate-slide-up">
  <h1 class="page-title">Product Catalog & Detailed Analysis</h1>
  <p style="color:#64748b; font-size:0.875rem; margin-top:4px; font-weight:500;">Browse dataset products by category or search specific items for detailed sustainability analysis.</p>
</div>

<!-- Category Quick Chips -->
<div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:1.5rem;">
  {#each categoryChips as chip}
    <button
      type="button"
      class={selectedCategory === chip.value ? "chip active" : "chip"}
      onclick={() => handleCategorySelect(chip.value)}
    >
      {chip.label}
    </button>
  {/each}
</div>

<!-- Search & Filter Card -->
<div class="card" style="margin-bottom:1.5rem; position:relative; z-index:50; overflow:visible;">
  <div style="display:grid; grid-template-columns:1fr 240px auto; gap:12px; align-items:center;">
    <div class="dropdown-container" style="position:relative; width:100%;">
      <input
        class="input"
        type="text"
        placeholder="Search product title, feature, or keyword (e.g. bamboo, bottle, soap)..."
        bind:value={searchQuery}
        oninput={searchProducts}
      />
      {#if searching}<div style="position:absolute; right:10px; top:10px; width:16px; height:16px; border:2px solid #16a34a; border-top-color:transparent; border-radius:50%; animation:spin 1s linear infinite;"></div>{/if}
    </div>

    <div>
      <select class="select" bind:value={selectedCategory} onchange={() => searchProducts()}>
        <option value="">All Categories ({categories.length})</option>
        {#each categories as cat}
          <option value={cat}>{cat.replace(/_and_/gi,' & ').replace(/_/g,' ')}</option>
        {/each}
      </select>
    </div>

    <button
      type="button"
      class="btn btn-secondary"
      onclick={() => { searchQuery = ''; selectedCategory = ''; selectedProductId = ''; productDetail = null; loadCatalog(); }}
    >
      Reset Filters
    </button>
  </div>
</div>

{#if loading}
  <LoadingSpinner message="Loading product analysis..." size="lg" />
{:else if error}
  <div class="card" style="border-color:#fca5a5; background:#fef2f2;"><p style="color:#b91c1c;">{error}</p></div>
{:else if productDetail}
  <!-- Single Product Inspection View -->
  <div style="margin-bottom:1rem; display:flex; justify-content:space-between; align-items:center;">
    <button class="btn btn-ghost" onclick={() => { productDetail = null; selectedProductId = ''; }}>
      ← Back to Product Catalog Results
    </button>
    <span class="badge-eco">Inspecting Product</span>
  </div>

  <div style="display:grid; grid-template-columns:minmax(0, 1fr); gap:1.5rem;" class="animate-fade-in">
    <!-- Left -->
    <div style="display:flex; flex-direction:column; gap:1.5rem;">
      <div class="card">
        <span class="badge-blue" style="margin-bottom:8px; display:inline-block;">{productDetail.main_category?.replace(/_/g,' ')}</span>
        <h2 style="font-size:1.25rem; font-weight:700; color:#0f172a; margin-bottom:8px;">{productDetail.title}</h2>
        <div style="display:flex; gap:16px; font-size:0.875rem; color:#64748b; margin-bottom:1rem; flex-wrap:wrap; font-weight:500;">
          <span>Rating: {productDetail.average_rating?.toFixed(2)} / 5</span>
          <span>({productDetail.rating_number} reviews)</span>
          <span style="color:#0f172a; font-weight:700;">${productDetail.price?.toFixed(2)}</span>
        </div>
        {#if productDetail.features?.length}
          <div style="margin-bottom:1rem;">
            <div style="font-size:0.7rem; color:#64748b; text-transform:uppercase; letter-spacing:0.05em; margin-bottom:8px; font-weight:600;">Features</div>
            <ul style="list-style:none; padding:0; margin:0; display:flex; flex-direction:column; gap:4px;">
              {#each productDetail.features.slice(0, 4) as f}
                <li style="font-size:0.875rem; color:#334155; display:flex; align-items:flex-start; gap:8px;">
                  <span style="color:#16a34a; margin-top:2px; flex-shrink:0;">•</span>{shortenProductText(f, 180)}
                </li>
              {/each}
            </ul>
            {#if productDetail.features.length > 4}
              <p style="font-size:0.75rem; color:#64748b; margin:6px 0 0 16px;">
                +{productDetail.features.length - 4} more features
              </p>
            {/if}
          </div>
        {/if}
        {#if productDetail.description?.length}
          <div>
            <div style="font-size:0.7rem; color:#64748b; text-transform:uppercase; letter-spacing:0.05em; margin-bottom:8px; font-weight:600;">Description</div>
            <p style="font-size:0.875rem; color:#475569; line-height:1.6;">{shortenProductText(productDetail.description[0], 360)}</p>
          </div>
        {/if}
      </div>

      <div class="card">
        <h3 class="section-title" style="margin-bottom:1rem;">Score Analysis</h3>
        <table class="table-eco">
          <thead><tr><th>Metric</th><th>Score</th><th style="min-width:120px;">Visualization</th><th>Source</th></tr></thead>
          <tbody>
            <tr>
              <td style="font-weight:600; color:#0f172a;">Sustainability Proxy</td>
              <td style="font-family:monospace; font-weight:700; color:#16a34a;">{((productDetail.sustainability_score||0)*100).toFixed(1)}%</td>
              <td><ProgressBar value={productDetail.sustainability_score||0} showPct={false} /></td>
              <td style="font-size:0.75rem; color:#64748b;">Keyword Analysis</td>
            </tr>
            <tr>
              <td style="font-weight:600; color:#0f172a;">Rating (normalized)</td>
              <td style="font-family:monospace; font-weight:700; color:#d97706;">{(((productDetail.average_rating||0)-1)/4*100).toFixed(1)}%</td>
              <td><ProgressBar value={((productDetail.average_rating||0)-1)/4} showPct={false} colorClass="linear-gradient(to right,#d97706,#f59e0b)" /></td>
              <td style="font-size:0.75rem; color:#64748b;">User Reviews</td>
            </tr>
          </tbody>
        </table>
        <p style="font-size:0.7rem; color:#94a3b8; margin-top:12px;">* Sustainability = EcoRank Proxy Score, not official certification.</p>
      </div>

      {#if cbRecs.length > 0}
        <div class="card">
          <h3 class="section-title" style="margin-bottom:1rem;">Similar Products (Top 5)</h3>
          <div style="display:flex; flex-direction:column;">
            {#each cbRecs as rec, i}
              <div style="display:flex; align-items:center; gap:12px; padding:10px 0; border-bottom:1px solid #f1f5f9;">
                <span style="color:#94a3b8; font-family:monospace; font-size:0.75rem; width:16px;">{i+1}</span>
                <div style="flex:1; min-width:0;">
                  <div style="font-size:0.875rem; font-weight:600; color:#0f172a; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{rec.title}</div>
                  <div style="font-size:0.7rem; color:#64748b;">{rec.main_category?.replace(/_/g,' ')}</div>
                </div>
                <span style="font-size:0.75rem; font-family:monospace; font-weight:700; color:#16a34a;">{((rec.ecorank_score||0)*100).toFixed(0)}%</span>
              </div>
            {/each}
          </div>
        </div>
      {/if}
    </div>

  </div>

{:else if catalogProducts.length > 0}
  <!-- Catalog Grid of Searched / Filtered Products -->
  <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:1rem;">
    <h2 class="section-title">
      Matching Products ({catalogProducts.length})
      {#if searchQuery}<span style="font-size:0.85rem; color:#64748b; font-weight:normal;">for "{searchQuery}"</span>{/if}
    </h2>
    <span class="badge-blue">Dataset Catalog</span>
  </div>

  <div style="display:grid; grid-template-columns:repeat(auto-fill, minmax(280px, 1fr)); gap:1.25rem;">
    {#each catalogProducts as p}
      <button type="button" class="card stat-card" style="display:flex; flex-direction:column; justify-content:space-between; height:100%; cursor:pointer; text-align:left; width:100%;" onclick={() => selectProduct(p)}>
        <div>
          <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px; margin-bottom:8px;">
            <span class="badge-blue" style="font-size:0.7rem;">{p.main_category?.replace(/_/g,' ')}</span>
            <span style="color:#16a34a; font-weight:700; font-size:0.75rem;">Eco {((p.sustainability_score||0)*100).toFixed(0)}%</span>
          </div>
          <h3 style="font-weight:700; color:#0f172a; font-size:0.95rem; line-height:1.4; margin-bottom:12px;" class="line-clamp-2">{p.title}</h3>
        </div>
        <div>
          <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.8rem; color:#64748b; border-top:1px solid #f1f5f9; padding-top:10px; margin-top:8px;">
            <span>Rating: {p.average_rating?.toFixed(1)} ({p.rating_number||0})</span>
            <span style="color:#0f172a; font-weight:700; font-size:0.95rem;">${p.price?.toFixed(2)}</span>
          </div>
          <span class="btn btn-teal" style="width:100%; margin-top:12px; font-size:0.75rem; padding:6px 0;">
            Inspect Product Scores →
          </span>
        </div>
      </button>
    {/each}
  </div>

{:else if !searchHasRun}
  <div class="card" style="border-style:dashed; border-color:#cbd5e1; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:4rem 2rem; text-align:center;">
    <h3 style="font-weight:600; color:#475569; margin-bottom:8px;">No Product Selected</h3>
    <p style="font-size:0.875rem; color:#64748b;">Search for a product above to analyze its scores.</p>
  </div>
{/if}
