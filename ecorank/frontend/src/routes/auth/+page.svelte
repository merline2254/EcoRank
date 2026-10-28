<script lang="ts">
  import { login, register, enableGuestMode, authError } from '../../lib/authStore';
  import { goto } from '$app/navigation';

  let mode = $state('login');
  let email = $state('');
  let password = $state('');
  let displayName = $state('');
  let loading = $state(false);

  async function handleSubmit() {
    loading = true;
    try {
      if (mode === 'login') await login(email, password);
      else await register(email, password, displayName);
      goto('/');
    } catch { /* authError store updated by functions */ }
    loading = false;
  }

  function handleGuestMode() {
    enableGuestMode();
    goto('/');
  }
</script>

<svelte:head><title>Sign In — EcoRank</title></svelte:head>

<div style="min-height:100vh; background:#020617; display:flex; align-items:center; justify-content:center; padding:1rem; position:relative; overflow:hidden;">
  <div style="position:absolute; top:25%; left:25%; width:350px; height:350px; background:rgba(5,46,22,0.15); border-radius:50%; filter:blur(80px); pointer-events:none;"></div>
  <div style="position:absolute; bottom:25%; right:25%; width:350px; height:350px; background:rgba(4,47,46,0.15); border-radius:50%; filter:blur(80px); pointer-events:none;"></div>

  <div style="position:relative; width:100%; max-width:420px;">
    <div style="text-align:center; margin-bottom:2rem;">
      <div style="display:inline-flex; align-items:center; gap:12px; margin-bottom:12px;">
        <div style="width:48px; height:48px; border-radius:14px; background:linear-gradient(135deg,#22c55e,#14b8a6); display:flex; align-items:center; justify-content:center; box-shadow:0 4px 20px rgba(5,46,22,0.5);">
          <svg style="width:24px; height:24px; color:white;" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
          </svg>
        </div>
        <div style="text-align:left;">
          <div style="font-size:1.5rem; font-weight:700; color:white;">EcoRank</div>
          <div style="font-size:0.8rem; color:#64748b;">Sustainable Recommendation Framework</div>
        </div>
      </div>
      <p style="font-size:0.8rem; color:#475569;">MCA Research Project</p>
    </div>

    <div class="card-glass" style="padding:2rem;">
      <div style="display:flex; background:#0f172a; border-radius:8px; padding:4px; margin-bottom:1.5rem;">
        <button onclick={() => mode = 'login'} style="flex:1; padding:8px; border-radius:6px; font-size:0.875rem; font-weight:500; border:none; cursor:pointer; transition:all 0.2s; background:{mode==='login'?'#16a34a':'transparent'}; color:{mode==='login'?'white':'#64748b'};">Sign In</button>
        <button onclick={() => mode = 'register'} style="flex:1; padding:8px; border-radius:6px; font-size:0.875rem; font-weight:500; border:none; cursor:pointer; transition:all 0.2s; background:{mode==='register'?'#16a34a':'transparent'}; color:{mode==='register'?'white':'#64748b'};">Register</button>
      </div>

      <form onsubmit={(e) => { e.preventDefault(); handleSubmit(); }} style="display:flex; flex-direction:column; gap:1rem;">
        {#if mode === 'register'}
          <div>
            <label for="display-name-input" style="font-size:0.75rem; color:#94a3b8; display:block; margin-bottom:4px;">Display Name</label>
            <input id="display-name-input" class="input" type="text" placeholder="Your name" bind:value={displayName} />
          </div>
        {/if}
        <div>
          <label for="email-input" style="font-size:0.75rem; color:#94a3b8; display:block; margin-bottom:4px;">Email</label>
          <input id="email-input" class="input" type="email" placeholder="you@example.com" bind:value={email} required />
        </div>
        <div>
          <label for="password-input" style="font-size:0.75rem; color:#94a3b8; display:block; margin-bottom:4px;">Password</label>
          <input id="password-input" class="input" type="password" placeholder="••••••••" bind:value={password} required />
        </div>
        {#if $authError}
          <div style="padding:10px; background:rgba(69,10,10,0.4); border:1px solid rgba(239,68,68,0.4); border-radius:6px; font-size:0.75rem; color:#fca5a5;">{$authError}</div>
        {/if}
        <button type="submit" class="btn btn-primary" style="width:100%; padding:12px;" disabled={loading}>
          {#if loading}<div style="width:16px; height:16px; border:2px solid white; border-top-color:transparent; border-radius:50%; animation:spin 1s linear infinite;"></div>{:else}{mode==='login'?'Sign In':'Create Account'}{/if}
        </button>
      </form>

      <div style="margin-top:1rem; padding-top:1rem; border-top:1px solid #1e293b;">
        <button class="btn btn-teal" style="width:100%; font-size:0.875rem;" onclick={handleGuestMode}>
          Guest / Viva Demo Mode (Bypass Auth)
        </button>
        <p style="font-size:0.7rem; color:#64748b; text-align:center; margin-top:8px;">Bypass authentication immediately for fast evaluator review.</p>
      </div>
    </div>
  </div>
</div>
