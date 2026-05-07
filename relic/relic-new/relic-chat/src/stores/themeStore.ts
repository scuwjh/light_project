import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export type ThemeType = 'default' | 'shadcn' | 'cartoon' | 'mui';

const themeOrder: ThemeType[] = ['default', 'shadcn', 'cartoon', 'mui'];

interface ThemeState {
  theme: ThemeType;
  setTheme: (theme: ThemeType) => void;
  nextTheme: () => void;
}

export const useThemeStore = create<ThemeState>()(
  persist(
    (set, get) => ({
      theme: 'shadcn',
      setTheme: (theme) => set({ theme }),
      nextTheme: () => {
        const currentIndex = themeOrder.indexOf(get().theme);
        const nextIndex = (currentIndex + 1) % themeOrder.length;
        set({ theme: themeOrder[nextIndex] });
      },
    }),
    {
      name: 'theme-storage',
    }
  )
);
