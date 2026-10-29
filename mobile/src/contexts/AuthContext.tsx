import AsyncStorage from '@react-native-async-storage/async-storage';
import { useQueryClient } from '@tanstack/react-query';
import React, { createContext, useCallback, useEffect, useMemo, useState } from 'react';
import { useColorScheme } from 'react-native';
import { logout as logoutRequest } from '../api/auth';
import { clearStoredAuthSession, registerUnauthorizedHandler } from '../api/authSession';
import { AuthContextType, Preferences, ThemeMode, UserInfo } from '../interfaces/auth';
import { defaultPreferences, normalizePreferences, resolveAppearance } from '../utils/appearance';
import { normalizeSubscriptionTier } from '../utils/subscriptionTier';
export const AuthContext = createContext<AuthContextType>({
  user: null,
  token: null,
  tier: null,
  loading: true,
  preferences: defaultPreferences,
  setPreferences: () => {},
  theme: 'dark',
  setTheme: () => {},
  login: async () => {},
  logout: async () => {},
});
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<UserInfo | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [tier, setTier] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [preferences, setPreferences] = useState<Preferences>(defaultPreferences);
  const systemTheme = useColorScheme();
  const theme = resolveAppearance(preferences.theme, systemTheme);
  const setTheme = useCallback((mode: ThemeMode) => {
    setPreferences(previous => ({ ...previous, theme: mode }));
  }, []);
  const clearAuthState = useCallback(async () => {
    setToken(null);
    setTier(null);
    setUser(null);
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
        let parsedPrefs: Partial<Preferences> | null = null;
        try {
          parsedPrefs = storedPrefs ? JSON.parse(storedPrefs) : null;
        } catch {
          /* Safe appearance fallback. */
        }
        const legacy: Preferences =
          storedTheme === 'light' || storedTheme === 'dark'
            ? { ...defaultPreferences, theme: storedTheme }
            : defaultPreferences;
        setPreferences(normalizePreferences(parsedPrefs, legacy));
        if (storedToken) {
          const parsedUser = storedUser ? JSON.parse(storedUser) : null;
          const parsedTier = normalizeSubscriptionTier(storedTier);
          if (
            !parsedUser ||
            typeof parsedUser !== 'object' ||
            Array.isArray(parsedUser) ||
            !parsedTier
          )
            throw new Error('Stored sign-in is incomplete');
          setToken(storedToken);
          setUser(parsedUser);
          setTier(parsedTier);
        }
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
  useEffect(() => registerUnauthorizedHandler(clearAuthState), [clearAuthState]);
  const login = async ({
    token,
    tier,
    user,
    preferences: prefs,
  }: {
    token: string;
    tier: string;
    user: UserInfo;
    preferences?: Partial<Preferences>;
  }) => {
    const normalizedTier = normalizeSubscriptionTier(tier);
    if (!normalizedTier) throw new Error('Unsupported subscription tier');
    await clearAuthState();
    const nextPreferences = normalizePreferences(prefs, preferences);
    await Promise.all([
      AsyncStorage.setItem('token', token),
      AsyncStorage.setItem('tier', normalizedTier),
      AsyncStorage.setItem('user', JSON.stringify(user)),
      AsyncStorage.setItem('preferences', JSON.stringify(nextPreferences)),
      AsyncStorage.setItem('theme', resolveAppearance(nextPreferences.theme, systemTheme)),
    ]);
    setToken(token);
    setTier(normalizedTier);
    setUser(user);
    setPreferences(nextPreferences);
  };
  const logout = async () => {
    // Register the remote cookie barrier before local clearing exposes sign-in.
    const remoteLogout = token ? logoutRequest(token) : Promise.resolve();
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
    [user, token, tier, loading, preferences, theme, setTheme, clearAuthState]
  );
  return <AuthContext.Provider value={contextValue}>{children}</AuthContext.Provider>;
}
