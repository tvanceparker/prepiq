import type { Preferences, ThemeMode } from '../interfaces/auth';

export const defaultPreferences: Preferences = { theme: 'dark', auto_logout_minutes: 30 };

export function normalizePreferences(
  value?: Partial<Preferences> | null,
  fallback = defaultPreferences
): Preferences {
  const theme = value?.theme;
  const minutes = value?.auto_logout_minutes;
  return {
    theme: theme === 'dark' || theme === 'light' || theme === 'system' ? theme : fallback.theme,
    auto_logout_minutes:
      typeof minutes === 'number' && Number.isInteger(minutes) && minutes >= 0 && minutes <= 120
        ? minutes
        : fallback.auto_logout_minutes,
  };
}

export function resolveAppearance(
  preference: unknown,
  system: string | null | undefined
): ThemeMode {
  if (preference === 'light' || preference === 'dark') return preference;
  return preference === 'system' && system === 'light' ? 'light' : 'dark';
}
