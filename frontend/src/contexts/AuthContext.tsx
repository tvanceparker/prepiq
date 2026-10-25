import React, { createContext, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { logout as logoutRequest } from '../api/auth';
import {
  clearAuthSession,
  getAccessToken,
  getStoredAuthSession,
  storeAuthSession,
  subscribeSessionChange,
} from '../api/session';
import useApplyTheme from '../hooks/useApplyTheme';
import { normalizeSubscriptionTier } from '../utils/subscriptionTier';
import type { AuthContextType, Preferences, ThemeMode } from '../interfaces/auth';

const DEFAULT_PREFERENCES: Preferences = { theme: 'light', auto_logout_minutes: 30 };

function normalizePreferences(value: Partial<Preferences> | null): Preferences {
  const minutes = value?.auto_logout_minutes;
  return {
    theme: ['light', 'dark', 'system'].includes(value?.theme ?? '') ? value!.theme! : 'light',
    auto_logout_minutes:
      typeof minutes === 'number' && Number.isInteger(minutes) && minutes >= 0 && minutes <= 120
        ? minutes
        : 30,
  };
}

function readStoredSession() {
  let preferences = DEFAULT_PREFERENCES;
  try {
    preferences = normalizePreferences(JSON.parse(localStorage.getItem('preferences') || 'null'));
  } catch {
    /* Invalid preferences use safe defaults. */
  }
  const { token, tier, user } = getStoredAuthSession();
  return { token, tier, user, preferences };
}

export const AuthContext = createContext<AuthContextType>({
  user: null,
  token: null,
  tier: null,
  loading: true,
  preferences: DEFAULT_PREFERENCES,
  setPreferences: () => {},
  theme: 'light',
  setTheme: () => {},
  login: async () => {},
  logout: async () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState(readStoredSession);
  const [loading, setLoading] = useState(true);
  const [preferences, updatePreferences] = useState(session.preferences);
  const identity = useRef(session.user);
  const theme = useApplyTheme(preferences.theme);

  const clearCachedData = useCallback(() => {
    // Cancellation happens before clearing so old requests cannot repopulate another account's cache.
    void queryClient.cancelQueries();
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    const unsubscribe = subscribeSessionChange(nextToken => {
      const next = nextToken
        ? readStoredSession()
        : {
            token: null,
            tier: null,
            user: null,
            preferences: DEFAULT_PREFERENCES,
          };
      const previous = identity.current;
      if (
        !next.user ||
        previous?.restaurant_id !== next.user.restaurant_id ||
        previous?.employee_id !== next.user.employee_id
      ) {
        clearCachedData();
      }
      identity.current = next.user;
      setSession(next);
      updatePreferences(next.preferences);
    });
    if (!session.user) clearAuthSession();
    setLoading(false);
    return unsubscribe;
    // Session changes are delivered by the subscription, not by re-registering it on refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clearCachedData]);

  const setPreferences = useCallback((next: Preferences) => {
    const normalized = normalizePreferences(next);
    localStorage.setItem('preferences', JSON.stringify(normalized));
    updatePreferences(normalized);
  }, []);

  const setTheme = useCallback((mode: ThemeMode) => {
    updatePreferences(previous => {
      const next = { ...previous, theme: mode };
      localStorage.setItem('preferences', JSON.stringify(next));
      return next;
    });
  }, []);

  const login = useCallback<AuthContextType['login']>(
    async ({ token, tier, user, preferences: prefs }) => {
      const normalizedTier = normalizeSubscriptionTier(tier);
      if (
        !token ||
        !normalizedTier ||
        typeof user.restaurant_id !== 'number' ||
        typeof user.employee_id !== 'number'
      ) {
        throw new Error('Invalid login response');
      }
      clearCachedData();
      const nextPreferences = normalizePreferences(prefs);
      localStorage.setItem('preferences', JSON.stringify(nextPreferences));
      storeAuthSession(token, normalizedTier, user);
    },
    [clearCachedData]
  );

  const logout = useCallback(async () => {
    const token = getAccessToken();
    // Local logout completes immediately even if the server is unavailable.
    const pendingLogout = logoutRequest(token);
    clearAuthSession();
    localStorage.setItem('preferences', JSON.stringify(DEFAULT_PREFERENCES));
    try {
      await pendingLogout;
    } catch {
      /* Local state is already cleared. */
    }
  }, []);

  const value = useMemo<AuthContextType>(
    () => ({
      user: session.user,
      token: session.token,
      tier: session.tier,
      loading,
      preferences,
      setPreferences,
      theme,
      setTheme,
      login,
      logout,
    }),
    [session, loading, preferences, setPreferences, theme, setTheme, login, logout]
  );

  const identityKey = session.user
    ? `${session.user.restaurant_id}:${session.user.employee_id}`
    : 'anonymous';
  return (
    <AuthContext.Provider value={value}>
      <React.Fragment key={identityKey}>{children}</React.Fragment>
    </AuthContext.Provider>
  );
}
