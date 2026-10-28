<script lang="ts">
  let {
    onSelect,
    onSearchSubmit,
    placeholder = "Search products e.g. cutting board, water bottle, shampoo...",
    initialQuery = ""
  }: {
    onSelect?: (product: any) => void;
    onSearchSubmit?: (query: string) => void;
    placeholder?: string;
    initialQuery?: string;
  } = $props();

  let query = $state('');
  let debounceTimer: any = null;

  $effect(() => {
    query = initialQuery;
  });

  function handleInput() {
    if (debounceTimer) clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      if (onSearchSubmit) {
        onSearchSubmit(query);
      }
    }, 250);
  }

  function triggerSearch() {
    if (debounceTimer) clearTimeout(debounceTimer);
    if (onSearchSubmit) {
      onSearchSubmit(query);
    }
  }

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === 'Enter') {
      triggerSearch();
    }
  }

  function clearSearch() {
    query = '';
    triggerSearch();
  }
</script>

<div style="position: relative; width: 100%;">
  <div
    style="
      display: flex;
      align-items: center;
      background: #ffffff;
      border: 1.5px solid #cbd5e1;
      border-radius: 12px;
      padding: 6px 8px 6px 16px;
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.05);
      transition: border-color 0.2s ease, box-shadow 0.2s ease;
      width: 100%;
    "
  >
    <!-- Search Green Lens Icon -->
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#16a34a" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0; margin-right: 12px;">
      <circle cx="11" cy="11" r="8"/>
      <path d="m21 21-4.3-4.3"/>
    </svg>

    <input
      type="text"
      style="
        flex: 1;
        background: transparent;
        border: none;
        outline: none;
        color: #0f172a;
        font-size: 1rem;
        font-weight: 500;
        height: 42px;
        width: 100%;
      "
      placeholder={placeholder}
      bind:value={query}
      oninput={handleInput}
      onkeydown={handleKeydown}
    />

    {#if query}
      <button
        type="button"
        style="
          background: transparent;
          border: none;
          color: #94a3b8;
          cursor: pointer;
          padding: 6px;
          font-size: 1rem;
          margin-right: 8px;
          display: flex;
          align-items: center;
          justify-content: center;
        "
        onclick={clearSearch}
        title="Clear Search"
      >
        ✕
      </button>
    {/if}

    <button
      type="button"
      class="btn btn-primary"
      style="
        padding: 0 22px;
        height: 42px;
        font-size: 0.9rem;
        font-weight: 600;
        display: flex;
        align-items: center;
        gap: 8px;
        border-radius: 8px;
        white-space: nowrap;
      "
      onclick={triggerSearch}
    >
      <span>Search Dataset</span>
    </button>
  </div>
</div>
