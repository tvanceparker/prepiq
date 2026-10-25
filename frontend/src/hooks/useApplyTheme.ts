import { useEffect, useState } from 'react';
import type { Preferences, ThemeMode } from '../interfaces/auth';

const DARK_SCHEME = '(prefers-color-scheme: dark)';

export default function useApplyTheme(preference: Preferences['theme']): ThemeMode {
  const [systemTheme, setSystemTheme] = useState<ThemeMode>(() =>
    window.matchMedia?.(DARK_SCHEME).matches ? 'dark' : 'light'
  );
  useEffect(() => {
    if (preference !== 'system' || !window.matchMedia) return;
    const media = window.matchMedia(DARK_SCHEME);
    const update = () => setSystemTheme(media.matches ? 'dark' : 'light');
    update();
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, [preference]);
  const resolved = preference === 'system' ? systemTheme : preference;
  useEffect(() => {
    document.documentElement.classList.toggle('dark', resolved === 'dark');
    localStorage.setItem('theme', resolved);
  }, [resolved]);
  return resolved;
}
