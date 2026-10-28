//const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const API_BASE_URL = 
  import.meta.env.PUBLIC_API_URL || 
  import.meta.env.VITE_API_URL || 
  'https://ecorank-api.onrender.com';
async function request<T = any>(
  method: string,
  path: string,
  body: Record<string, any> | null = null,
  retries = 2,
  delayMs = 500
): Promise<T> {
  const options: RequestInit = {
    method,
    headers: { 'Content-Type': 'application/json' },
  };
  if (body) {
    options.body = JSON.stringify(body);
  }

  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(`${API_BASE}${path}`, options);
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Unknown error' }));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      return await res.json();
    } catch (err: any) {
      const isNetworkError =
        err.name === 'TypeError' ||
        err.message?.includes('fetch') ||
        err.message?.includes('Failed to fetch');
      if (isNetworkError && attempt < retries) {
        await new Promise((resolve) => setTimeout(resolve, delayMs * (attempt + 1)));
        continue;
      }
      throw err;
    }
  }
  throw new Error('Failed to connect to EcoRank backend');
}

export const api = {
  health:      () => request('GET', '/api/health'),
  modelStatus: () => request('GET', '/api/model-status'),
  statistics:  () => request('GET', '/api/statistics'),

  products:   (params: Record<string, any> = {}) => {
    const qs = new URLSearchParams(
      Object.fromEntries(Object.entries(params).filter(([, v]) => v != null))
    ).toString();
    return request('GET', `/api/products${qs ? '?' + qs : ''}`);
  },
  product:    (id: string | number) => request('GET', `/api/products/${id}`),
  categories: () => request('GET', '/api/categories'),

  /**
   * Primary recommendation endpoint – Cascaded Content-Knowledge Hybrid.
   * @param payload.query            Free-text search query
   * @param payload.user_preferences { stance, price_sensitivity }
   * @param payload.weights          Optional w_rel, w_eco, w_val, w_rat overrides
   * @param payload.top_k            Number of results
   * @param payload.category         Optional category filter
   */
  recommend: (payload: {
    query: string;
    user_preferences?: Record<string, string>;
    weights?: Record<string, number>;
    top_k?: number;
    category?: string;
  }) => request('POST', '/api/recommend', payload),

  /**
   * Alias for recommend – kept for backward compatibility with existing page routes.
   */
  ecorank: (payload: {
    query: string;
    user_preferences?: Record<string, string>;
    weights?: Record<string, number>;
    top_k?: number;
    category?: string;
  }) => request('POST', '/api/ecorank', payload),

  /**
   * Manual weight override endpoint for comparative analytics.
   * @param payload.query   Search query
   * @param payload.w_rel   Raw relevance weight (will be L1-normalised)
   * @param payload.w_eco   Raw eco weight
   * @param payload.w_val   Raw value (price) weight
   * @param payload.w_rat   Raw rating weight
   */
  optimize: (payload: {
    query: string;
    w_rel?: number;
    w_eco?: number;
    w_val?: number;
    w_rat?: number;
    top_k?: number;
    category?: string;
    include_pareto?: boolean;
    user_preferences?: Record<string, string>;
  }) => request('POST', '/api/optimize', payload),

  sustainability:        (product_id: string | number) => request('POST', '/api/sustainability', { product_id }),
  sustainabilityAnalysis: () => request('GET', '/api/sustainability/analysis'),
  evaluation:            () => request('GET', '/api/evaluation'),
};
