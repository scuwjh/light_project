import { useEffect, useState } from 'react';

type ThemePreference = 'light' | 'dark' | 'system';

const STORAGE_KEY = 'order_query_theme_preference';

const getSystemTheme = (): 'light' | 'dark' =>
  window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';

const applyThemeClass = (theme: 'light' | 'dark') => {
  const root = document.documentElement;
  if (theme === 'dark') {
    root.classList.add('dark');
  } else {
    root.classList.remove('dark');
  }
  root.dataset.theme = theme;
  root.style.colorScheme = theme;
};

export const useTheme = () => {
  const [preference, setPreference] = useState<ThemePreference>('system');
  const [resolvedTheme, setResolvedTheme] = useState<'light' | 'dark'>(getSystemTheme());

  useEffect(() => {
    const stored = localStorage.getItem(STORAGE_KEY) as ThemePreference | null;
    if (stored) {
      setPreference(stored);
    }
  }, []);

  useEffect(() => {
    const systemTheme = getSystemTheme();
    const nextTheme = preference === 'system' ? systemTheme : preference;
    applyThemeClass(nextTheme);
    setResolvedTheme(nextTheme);
    localStorage.setItem(STORAGE_KEY, preference);

    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const handleMediaChange = (event: MediaQueryListEvent) => {
      if (preference === 'system') {
        const updatedTheme = event.matches ? 'dark' : 'light';
        applyThemeClass(updatedTheme);
        setResolvedTheme(updatedTheme);
      }
    };

    media.addEventListener('change', handleMediaChange);
    return () => media.removeEventListener('change', handleMediaChange);
  }, [preference]);

  const cyclePreference = () => {
    setPreference((prev) => {
      if (prev === 'system') return 'dark';
      if (prev === 'dark') return 'light';
      return 'system';
    });
  };

  return {
    preference,
    resolvedTheme,
    cyclePreference,
  };
};

