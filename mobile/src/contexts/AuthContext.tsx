import AsyncStorage from '@react-native-async-storage/async-storage';
import { useQueryClient } from '@tanstack/react-query';
import React, { createContext, useCallback, useEffect, useMemo, useState } from 'react';
import { logout as logoutRequest } from '../api/auth';
import { clearStoredAuthSession, registerUnauthorizedHandler } from '../api/authSession';
import { AuthContextType, Preferences, ThemeMode, UserInfo } from '../interfaces/auth';
import { normalizeSubscriptionTier } from '../utils/subscriptionTier';

export const AuthContext = createContext<AuthContextType>({
  user: null,
  token: null,
  tier: null,
  loading: true,
  preferences: { theme: 'light', auto_logout_minutes: 30 },
  setPreferences: () => {},
  theme: 'light',
  setTheme: () => {},
  login: async () => {},
  logout: async () => {},
});

const defaultPreferences: Preferences = { theme: 'light', auto_logout_minutes: 30 };

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<UserInfo | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [tier, setTier] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [preferences, setPreferences] = useState<Preferences>(defaultPreferences);
  const [theme, setTheme] = useState<ThemeMode>('light');

  const clearAuthState = useCallback(async () => {
    setToken(null);
    setTier(null);
    setUser(null);
    // Stop old requests before clearing their results; tenant query keys are shared.
    await Promise.all([queryClient.cancelQueries(), clearStoredAuthSession()]);
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    (async () => {
      try {
        const [storedToken, storedUser, storedTier, storedPrefs, storedTheme] = await Promise.all([
          AsyncStorage.getItem('token'),
          AsyncStorage.getItem('user'),
          AsyncStorage.getItem('tier'),
          AsyncStorage.getItem('preferences'),
          AsyncStorage.getItem('theme'),
        ]);
        if (storedToken) {
          const parsedUser = storedUser ? JSON.parse(storedUser) : null;
          const parsedTier = normalizeSubscriptionTier(storedTier);
          if (
            !parsedUser ||
            typeof parsedUser !== 'object' ||
            Array.isArray(parsedUser) ||
            !parsedTier
          ) {
            throw new Error('Stored sign-in is incomplete');
          }
          setToken(storedToken);
          setUser(parsedUser);
          setTier(parsedTier);
        }
        if (storedPrefs) setPreferences(JSON.parse(storedPrefs));
        if (storedTheme === 'light' || storedTheme === 'dark') setTheme(storedTheme);
      } catch {
        await clearAuthState();
      } finally {
        setLoading(false);
      }
    })();
  }, [clearAuthState]);

  useEffect(() => {
    if (!loading) void AsyncStorage.setItem('theme', theme);
  }, [theme, loading]);

  useEffect(() => {
    if (!loading) void AsyncStorage.setItem('preferences', JSON.stringify(preferences));
  }, [preferences, loading]);

  useEffect(() => {
    const unregister = registerUnauthorizedHandler(async () => {
      await clearAuthState();
    });

    return unregister;
  }, [clearAuthState]);

  const login = async ({
    token,
    tier,
    user,
    preferences: prefs,
  }: {
    token: string;
    tier: string;
    user: UserInfo;
    preferences?: Preferences;
  }) => {
    const normalizedTier = normalizeSubscriptionTier(tier);
    if (!normalizedTier) throw new Error('Unsupported subscription tier');
    await clearAuthState();
    const newPrefs = prefs || defaultPreferences;
    const nextTheme = newPrefs.theme !== 'system' ? newPrefs.theme : 'light';
    await Promise.all([
      AsyncStorage.setItem('token', token),
      AsyncStorage.setItem('tier', normalizedTier),
      AsyncStorage.setItem('user', JSON.stringify(user)),
      AsyncStorage.setItem('preferences', JSON.stringify(newPrefs)),
      AsyncStorage.setItem(
        'theme',
        (newPrefs.theme !== 'system' ? newPrefs.theme : 'light') as string
      ),
    ]);
    setToken(token);
    setTier(normalizedTier);
    setUser(user);
    setPreferences(newPrefs);
    setTheme(nextTheme);
  };

  const logout = async () => {
    const previousToken = token;
    // Register the remote logout barrier before local clearing can expose login.
    const remoteLogout = previousToken ? logoutRequest(previousToken) : Promise.resolve();
    setPreferences(defaultPreferences);
    setTheme('light');
    await clearAuthState();
    await remoteLogout;
  };

  const contextValue = useMemo<AuthContextType>(
    () => ({
      user,
      token,
      tier,
      loading,
      preferences,
      setPreferences,
      theme,
      setTheme,
      login,
      logout,
    }),
    [user, token, tier, loading, preferences, theme, clearAuthState]
  );

  return <AuthContext.Provider value={contextValue}>{children}</AuthContext.Provider>;
}
