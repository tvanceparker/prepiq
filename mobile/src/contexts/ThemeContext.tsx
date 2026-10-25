import React, { createContext, useContext, useMemo } from 'react';
import { AuthContext } from './AuthContext';

type ThemeName = 'light' | 'dark';

interface ThemeContextValue {
  themeName: ThemeName;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const { theme: themeName, setTheme } = useContext(AuthContext);
  const toggleTheme = () => setTheme(themeName === 'light' ? 'dark' : 'light');

  const value = useMemo(() => ({ themeName, toggleTheme }), [themeName, setTheme]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useAppTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error('useAppTheme must be used within ThemeProvider');
  return ctx;
}

export const isDark = (name: ThemeName) => name === 'dark';
