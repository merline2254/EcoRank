<script lang="ts">
  import '../app.css';
  import Sidebar from '../components/Sidebar.svelte';
  import EcoPreferencesModal from '../components/EcoPreferencesModal.svelte';
  import { page } from '$app/stores';

  let { children } = $props();

  const publicPages = ['/auth'];
  let currentPath = $state('');

  $effect(() => {
    currentPath = $page.url.pathname;
  });

  let isPublic = $derived(publicPages.includes(currentPath));
</script>

{#if isPublic}
  {@render children()}
{:else}
  <div style="display:flex; min-height:100vh; background:#f8fafc;">
    <Sidebar />
    <main style="flex:1; margin-left:256px; min-height:100vh;">
      <div style="padding:1.5rem; max-width:80rem; margin:0 auto;">
        {@render children()}
      </div>
    </main>
    <EcoPreferencesModal />
  </div>
{/if}
