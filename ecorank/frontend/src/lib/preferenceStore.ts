import { writable } from 'svelte/store';
import { db } from './firebase';
import { doc, getDoc, setDoc } from 'firebase/firestore';

export interface UserPreferences {
  materialPreference: 'plastic_free' | 'recycled' | 'organic' | 'none';
  energySensitivity: 'high' | 'medium' | 'low';
  priceSensitivity: 'high' | 'moderate' | 'low';
  ecoTradeOffTolerance: 'strictly_green' | 'balanced' | 'performance_first';
}

export const defaultPreferences: UserPreferences = {
  materialPreference: 'plastic_free',
  energySensitivity: 'high',
  priceSensitivity: 'moderate',
  ecoTradeOffTolerance: 'balanced'
};

/**
 * Map structured UI preferences → backend stance/price_sensitivity keys
 * used by ContentKnowledgeRecommender.derive_weights().
 */
function toBackendPreferences(prefs: UserPreferences): Record<string, string> {
  let stance = 'Balanced';
  if (prefs.ecoTradeOffTolerance === 'strictly_green') stance = 'Strictly Sustainable';
  else if (prefs.ecoTradeOffTolerance === 'performance_first') stance = 'Relevance-First';

  let price_sensitivity = 'Balanced';
  if (prefs.priceSensitivity === 'high') price_sensitivity = 'Budget-Driven';
  else if (prefs.priceSensitivity === 'low') price_sensitivity = 'Quality-First';

  return { stance, price_sensitivity };
}

function createPreferenceStore() {
  const { subscribe, set } = writable<UserPreferences>(defaultPreferences);
  const isOpen = writable<boolean>(false);

  return {
    subscribe,
    isOpen,
    openModal: () => isOpen.set(true),
    closeModal: () => isOpen.set(false),

    setPreferences: async (prefs: UserPreferences, userId?: string) => {
      set(prefs);
      if (typeof window !== 'undefined') {
        localStorage.setItem('ecorank_user_preferences', JSON.stringify(prefs));
      }

      if (userId && userId !== 'guest_viva_evaluator' && db) {
        try {
          const userRef = doc(db, 'users', userId, 'preferences', 'ecoProfile');
          await setDoc(userRef, { ...prefs, updatedAt: new Date().toISOString() }, { merge: true });
        } catch (e) {
          console.warn('Firestore preference save skipped/unavailable:', e);
        }
      }
    },

    loadPreferences: async (userId?: string) => {
      if (userId && userId !== 'guest_viva_evaluator' && db) {
        try {
          const userRef = doc(db, 'users', userId, 'preferences', 'ecoProfile');
          const snap = await getDoc(userRef);
          if (snap.exists()) {
            const data = snap.data() as UserPreferences;
            set(data);
            return data;
          }
        } catch (e) {
          console.warn('Firestore load failed, checking localStorage fallback:', e);
        }
      }
      if (typeof window !== 'undefined') {
        const cached = localStorage.getItem('ecorank_user_preferences');
        if (cached) {
          try {
            const parsed = JSON.parse(cached);
            set(parsed);
            return parsed;
          } catch {}
        }
      }
      set(defaultPreferences);
      return defaultPreferences;
    },

    reset: () => set(defaultPreferences),

    /**
     * Convert structured preferences → backend user_preferences dict
     * (passed to ContentKnowledgeRecommender.derive_weights).
     */
    toBackendPreferences,

    /**
     * Derive L1-normalised 4-weight vector [w_rel, w_eco, w_val, w_rat]
     * for local UI display / manual weight panels.
     *
     * Mirrors the logic in ContentKnowledgeRecommender.derive_weights().
     */
    toWeights: (prefs: UserPreferences) => {
      // Base defaults matching ContentKnowledgeRecommender
      let v_rel = 0.35;
      let v_eco = 0.35;
      let v_val = 0.15;
      let v_rat = 0.15;

      // Eco trade-off stance → w_eco / w_rel shift
      if (prefs.ecoTradeOffTolerance === 'strictly_green') {
        v_eco = 0.55;
        v_rel = 0.20;
      } else if (prefs.ecoTradeOffTolerance === 'performance_first') {
        v_eco = 0.15;
        v_rel = 0.55;
      }

      // Energy sensitivity → additional eco boost
      if (prefs.energySensitivity === 'high') {
        v_eco = Math.min(v_eco + 0.05, 0.75);
      } else if (prefs.energySensitivity === 'low') {
        v_eco = Math.max(v_eco - 0.05, 0.05);
      }

      // Price sensitivity → value weight
      if (prefs.priceSensitivity === 'high') {
        v_val = 0.30;
      } else if (prefs.priceSensitivity === 'low') {
        v_val = 0.05;
        v_rat = 0.25;
      }

      // L1 normalisation
      const sum = v_rel + v_eco + v_val + v_rat;
      const weights = {
        w_rel: Math.round((v_rel / sum) * 100) / 100,
        w_eco: Math.round((v_eco / sum) * 100) / 100,
        w_val: Math.round((v_val / sum) * 100) / 100,
        w_rat: Math.round((v_rat / sum) * 100) / 100,
      };

      // Build eco keyword hints for the search bar
      const keywords: string[] = [];
      if (prefs.materialPreference === 'plastic_free') {
        keywords.push('plastic-free', 'bamboo', 'biodegradable', 'compostable');
      } else if (prefs.materialPreference === 'recycled') {
        keywords.push('recycled', 'upcycled', 'post-consumer');
      } else if (prefs.materialPreference === 'organic') {
        keywords.push('organic', 'chemical-free', 'non-toxic', 'natural');
      }
      if (prefs.energySensitivity === 'high') {
        keywords.push('energy-efficient', 'solar', 'rechargeable');
      }

      return { weights, keywords: keywords.join(', ') };
    }
  };
}

export const preferenceStore = createPreferenceStore();
