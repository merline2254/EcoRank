import { writable, derived, type Writable } from 'svelte/store';
import { auth } from './firebase';
import { 
  signInWithEmailAndPassword, 
  createUserWithEmailAndPassword, 
  signOut, 
  onAuthStateChanged,
  type User as FirebaseUser
} from 'firebase/auth';

export interface UserProfile {
  uid: string;
  email: string;
  displayName?: string;
  isGuest?: boolean;
}

export const user: Writable<UserProfile | null> = writable(null);
export const authLoading: Writable<boolean> = writable(true);
export const authError: Writable<string> = writable('');
export const isAuthenticated = derived(user, ($u) => $u !== null);
export const isGuestMode = derived(user, ($u) => $u?.isGuest === true);

// Initialize Firebase Auth Listener on startup
if (typeof window !== 'undefined' && auth) {
  onAuthStateChanged(auth, (fbUser: FirebaseUser | null) => {
    if (fbUser) {
      user.set({
        uid: fbUser.uid,
        email: fbUser.email || '',
        displayName: fbUser.displayName || fbUser.email?.split('@')[0] || 'User',
        isGuest: false
      });
    } else {
      // Check if guest mode stored in localStorage
      const guestFlag = localStorage.getItem('ecorank_guest_mode');
      if (guestFlag === 'true') {
        user.set({
          uid: 'guest_viva_evaluator',
          email: 'guest@ecorank.demo',
          displayName: 'Guest Evaluator (Demo Mode)',
          isGuest: true
        });
      } else {
        user.set(null);
      }
    }
    authLoading.set(false);
  });
} else {
  if (typeof window !== 'undefined') {
    authLoading.set(false);
  }
}

export async function login(email: string, pass: string): Promise<void> {
  authError.set('');
  try {
    if (auth && auth.app?.options?.apiKey) {
      const cred = await signInWithEmailAndPassword(auth, email, pass);
      user.set({
        uid: cred.user.uid,
        email: cred.user.email || email,
        displayName: cred.user.displayName || email.split('@')[0],
        isGuest: false
      });
      localStorage.removeItem('ecorank_guest_mode');
    } else {
      // Demo authentication simulation when Firebase API key is unconfigured
      user.set({
        uid: `user_${Date.now()}`,
        email: email,
        displayName: email.split('@')[0] || 'Demo User',
        isGuest: false
      });
      localStorage.removeItem('ecorank_guest_mode');
    }
  } catch (e: any) {
    authError.set(e.message || 'Login failed');
    throw e;
  }
}

export async function register(email: string, pass: string, displayName?: string): Promise<void> {
  authError.set('');
  try {
    if (auth && auth.app?.options?.apiKey) {
      const cred = await createUserWithEmailAndPassword(auth, email, pass);
      user.set({
        uid: cred.user.uid,
        email: cred.user.email || email,
        displayName: displayName || email.split('@')[0],
        isGuest: false
      });
      localStorage.removeItem('ecorank_guest_mode');
    } else {
      user.set({
        uid: `user_${Date.now()}`,
        email: email,
        displayName: displayName || email.split('@')[0] || 'Registered User',
        isGuest: false
      });
      localStorage.removeItem('ecorank_guest_mode');
    }
  } catch (e: any) {
    authError.set(e.message || 'Registration failed');
    throw e;
  }
}

export function enableGuestMode(): void {
  if (typeof window !== 'undefined') {
    localStorage.setItem('ecorank_guest_mode', 'true');
  }
  user.set({
    uid: 'guest_viva_evaluator',
    email: 'guest@ecorank.demo',
    displayName: 'Guest Evaluator (Demo Mode)',
    isGuest: true
  });
  authError.set('');
}

export async function logout(): Promise<void> {
  if (auth && auth.currentUser) {
    await signOut(auth).catch(() => {});
  }
  if (typeof window !== 'undefined') {
    localStorage.removeItem('ecorank_guest_mode');
  }
  user.set(null);
}
