import type { UserInfo } from '../interfaces/auth';
import { normalizeSubscriptionTier } from '../utils/subscriptionTier';

type SessionListener = (token: string | null) => void;
interface StoredSession {
  id: string | null;
  token: string | null;
  tier: string | null;
  user: UserInfo | null;
}

const SESSION_KEY = 'prepiq.auth';
const TOKEN_PREFIX = 'prepiq.auth.token.';
const AUTH_KEYS = ['token', 'tier', 'user'] as const;
const EMPTY_SESSION: StoredSession = { id: null, token: null, tier: null, user: null };
const listeners = new Set<SessionListener>();
let sessionVersion = 0;

export const getSessionVersion = () => sessionVersion;

/** One atomic record identifies the account; refresh never replaces that record. */
export function getStoredAuthSession(): StoredSession {
  const stored = localStorage.getItem(SESSION_KEY);
  try {
    const value =
      stored === null
        ? {
            id: 'legacy',
            token: localStorage.getItem('token'),
            tier: localStorage.getItem('tier'),
            user: JSON.parse(localStorage.getItem('user') || 'null'),
          }
        : JSON.parse(stored);
    const tier = normalizeSubscriptionTier(value?.tier);
    if (
      typeof value?.id !== 'string' ||
      !value.id ||
      typeof value.token !== 'string' ||
      !value.token ||
      !tier ||
      typeof value.user?.restaurant_id !== 'number' ||
      typeof value.user?.employee_id !== 'number'
    ) {
      return EMPTY_SESSION;
    }
    const id =
      stored === null
        ? 'legacy:' + value.user.restaurant_id + ':' + value.user.employee_id
        : value.id;
    return {
      id,
      tier,
      user: value.user,
      token: localStorage.getItem(TOKEN_PREFIX + id) || value.token,
    };
  } catch {
    return EMPTY_SESSION;
  }
}

export const getSessionId = () => getStoredAuthSession().id;
export const getAccessToken = () => getStoredAuthSession().token;

function notifySessionChange() {
  const token = getAccessToken();
  listeners.forEach(listener => listener(token));
}

export function subscribeSessionChange(listener: SessionListener) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function storeAuthSession(token: string, tier: string, user: object) {
  const previousId = getSessionId();
  const id = window.crypto?.randomUUID?.() ?? Date.now() + ':' + Math.random();
  sessionVersion += 1;
  localStorage.setItem(SESSION_KEY, JSON.stringify({ id, token, tier, user }));
  // Keep old stored sessions readable during the migration to the atomic record.
  localStorage.setItem('token', token);
  localStorage.setItem('tier', tier);
  localStorage.setItem('user', JSON.stringify(user));
  if (previousId) localStorage.removeItem(TOKEN_PREFIX + previousId);
  notifySessionChange();
}

export function clearAuthSession() {
  const previousId = getSessionId();
  sessionVersion += 1;
  // A tombstone prevents fallback to partially cleared legacy keys in another tab.
  localStorage.setItem(SESSION_KEY, JSON.stringify(EMPTY_SESSION));
  AUTH_KEYS.forEach(key => localStorage.removeItem(key));
  if (previousId) localStorage.removeItem(TOKEN_PREFIX + previousId);
  notifySessionChange();
}

/** Old refreshes can write only their own token slot, never another account's identity. */
export function storeRefreshedToken(
  token: string,
  expectedVersion: number,
  expectedId: string | null
): boolean {
  if (expectedVersion !== sessionVersion || !expectedId || expectedId !== getSessionId())
    return false;
  const key = TOKEN_PREFIX + expectedId;
  localStorage.setItem(key, token);
  if (expectedVersion !== sessionVersion || expectedId !== getSessionId()) {
    localStorage.removeItem(key);
    return false;
  }
  notifySessionChange();
  return true;
}

export function expireAuthSession(expectedVersion: number, expectedId: string | null) {
  if (expectedVersion === sessionVersion && expectedId === getSessionId()) clearAuthSession();
}

// Durable identity checks also protect requests before this queued event is delivered.
window.addEventListener('storage', event => {
  if (event.storageArea !== localStorage) return;
  if (event.key === null || event.key === SESSION_KEY || AUTH_KEYS.some(key => key === event.key)) {
    sessionVersion += 1;
    notifySessionChange();
  } else if (event.key === TOKEN_PREFIX + getSessionId()) {
    notifySessionChange();
  }
});
