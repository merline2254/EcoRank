<script lang="ts">
  import { preferenceStore, type UserPreferences } from '../lib/preferenceStore.js';
  import { user } from '../lib/authStore.js';

  let { onApply }: { onApply?: (weights: any, keywords: string) => void } = $props();

  let isModalOpen = $state(false);
  let localPrefs: UserPreferences = $state({
    materialPreference: 'plastic_free',
    energySensitivity: 'high',
    priceSensitivity: 'moderate',
    ecoTradeOffTolerance: 'balanced'
  });

  $effect(() => {
    const unsub = preferenceStore.isOpen.subscribe((open) => {
      isModalOpen = open;
    });
    return unsub;
  });

  $effect(() => {
    const unsub = preferenceStore.subscribe((p) => {
      localPrefs = { ...p };
    });
    return unsub;
  });

  function close() {
    preferenceStore.closeModal();
  }

  async function handleSave() {
    const currentUserId = $user?.uid;
    await preferenceStore.setPreferences(localPrefs, currentUserId);
    const { weights, keywords } = preferenceStore.toWeights(localPrefs);
    if (onApply) {
      onApply(weights, keywords);
    }
    close();
  }
</script>

{#if isModalOpen}
  <div style="
    position: fixed; inset: 0; z-index: 10000;
    background: rgba(15, 23, 42, 0.6); backdrop-filter: blur(8px);
    display: flex; align-items: center; justify-content: center; padding: 1rem;
    animation: fadeIn 0.2s ease-out;
  " onclick={close} role="presentation">
    <div style="
      background: #ffffff; border: 1px solid #cbd5e1; border-radius: 1rem;
      width: 100%; max-width: 32rem; padding: 1.5rem; box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.25);
      display: flex; flex-direction: column; gap: 1.25rem;
    " onclick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-labelledby="modal-title">
      
      <!-- Header -->
      <div style="display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #e2e8f0; padding-bottom: 0.75rem;">
        <div style="display: flex; align-items: center; gap: 0.5rem;">
          <h2 id="modal-title" style="font-size: 1.125rem; font-weight: 700; color: #0f172a; margin: 0;">User Eco Profile & Preferences</h2>
        </div>
        <button onclick={close} style="background: none; border: none; color: #64748b; font-size: 1.25rem; cursor: pointer;">✕</button>
      </div>

      <div style="font-size: 0.8rem; color: #64748b; margin: 0;">
        Configure your environmental priorities to dynamically calibrate default optimization weights (<b>w₁ &hellip; w₅</b>).
        {#if $user}
          <span style="color: #16a34a; display: block; margin-top: 4px; font-weight:600;">
            Active User: <b>{$user.displayName || $user.email}</b> ({$user.isGuest ? 'Guest Mode' : 'Firestore Sync Enabled'})
          </span>
        {/if}
      </div>

      <!-- 4 Quick Preference Selections Grid -->
      <div style="display: flex; flex-direction: column; gap: 1rem;">
        
        <!-- Selection 1: Material Preference -->
        <div style="background: #f8fafc; padding: 0.875rem; border-radius: 0.5rem; border: 1px solid #e2e8f0;">
          <span style="font-size: 0.8rem; font-weight: 600; color: #0f172a; display: block; margin-bottom: 6px;">1. Primary Material Concern</span>
          <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px;">
            <button
              type="button"
              class="btn {localPrefs.materialPreference === 'plastic_free' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size: 0.7rem; padding: 6px 4px; font-weight: 600;"
              onclick={() => localPrefs.materialPreference = 'plastic_free'}>
              Plastic-Free
            </button>
            <button
              type="button"
              class="btn {localPrefs.materialPreference === 'recycled' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size: 0.7rem; padding: 6px 4px; font-weight: 600;"
              onclick={() => localPrefs.materialPreference = 'recycled'}>
              Recycled
            </button>
            <button
              type="button"
              class="btn {localPrefs.materialPreference === 'organic' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size: 0.7rem; padding: 6px 4px; font-weight: 600;"
              onclick={() => localPrefs.materialPreference = 'organic'}>
              Organic
            </button>
            <button
              type="button"
              class="btn {localPrefs.materialPreference === 'none' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size: 0.7rem; padding: 6px 4px; font-weight: 600;"
              onclick={() => localPrefs.materialPreference = 'none'}>
              No Pref
            </button>
          </div>
        </div>

        <!-- Selection 2: Energy Sensitivity -->
        <div style="background: #f8fafc; padding: 0.875rem; border-radius: 0.5rem; border: 1px solid #e2e8f0;">
          <span style="font-size: 0.8rem; font-weight: 600; color: #0f172a; display: block; margin-bottom: 6px;">2. Energy & Efficiency Sensitivity</span>
          <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px;">
            <button
              type="button"
              class="btn {localPrefs.energySensitivity === 'high' ? 'btn-teal' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.energySensitivity = 'high'}>
              High
            </button>
            <button
              type="button"
              class="btn {localPrefs.energySensitivity === 'medium' ? 'btn-teal' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.energySensitivity = 'medium'}>
              Moderate
            </button>
            <button
              type="button"
              class="btn {localPrefs.energySensitivity === 'low' ? 'btn-teal' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.energySensitivity = 'low'}>
              Low
            </button>
          </div>
        </div>

        <!-- Selection 3: Price Sensitivity / Value Priority -->
        <div style="background: #f8fafc; padding: 0.875rem; border-radius: 0.5rem; border: 1px solid #e2e8f0;">
          <span style="font-size: 0.8rem; font-weight: 600; color: #0f172a; display: block; margin-bottom: 6px;">3. Price Value Sensitivity</span>
          <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px;">
            <button
              type="button"
              class="btn {localPrefs.priceSensitivity === 'high' ? 'btn-secondary' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.priceSensitivity = 'high'}>
              Budget-Driven
            </button>
            <button
              type="button"
              class="btn {localPrefs.priceSensitivity === 'moderate' ? 'btn-secondary' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.priceSensitivity = 'moderate'}>
              Balanced
            </button>
            <button
              type="button"
              class="btn {localPrefs.priceSensitivity === 'low' ? 'btn-secondary' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.priceSensitivity = 'low'}>
              Quality-First
            </button>
          </div>
        </div>

        <!-- Selection 4: Eco vs Utility Trade-Off Stance -->
        <div style="background: #f8fafc; padding: 0.875rem; border-radius: 0.5rem; border: 1px solid #e2e8f0;">
          <span style="font-size: 0.8rem; font-weight: 600; color: #0f172a; display: block; margin-bottom: 6px;">4. Eco vs. Utility Trade-Off Stance</span>
          <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px;">
            <button
              type="button"
              class="btn {localPrefs.ecoTradeOffTolerance === 'strictly_green' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.ecoTradeOffTolerance = 'strictly_green'}>
              Strictly Sustainable
            </button>
            <button
              type="button"
              class="btn {localPrefs.ecoTradeOffTolerance === 'balanced' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.ecoTradeOffTolerance = 'balanced'}>
              Balanced
            </button>
            <button
              type="button"
              class="btn {localPrefs.ecoTradeOffTolerance === 'performance_first' ? 'btn-primary' : 'btn-ghost'}"
              style="font-size: 0.75rem; padding: 6px;"
              onclick={() => localPrefs.ecoTradeOffTolerance = 'performance_first'}>
              Relevance-First
            </button>
          </div>
        </div>

      </div>

      <!-- Action Footer -->
      <div style="display: flex; gap: 8px; justify-content: flex-end; border-top: 1px solid #e2e8f0; padding-top: 0.75rem;">
        <button class="btn btn-ghost" onclick={close}>Cancel</button>
        <button class="btn btn-primary" onclick={handleSave}>
          Save & Auto-Calibrate Optimization Sliders
        </button>
      </div>

    </div>
  </div>
{/if}
