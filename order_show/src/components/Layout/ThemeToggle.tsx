import React from 'react';
import { Laptop2, Moon, Sun } from 'lucide-react';
import { useTheme } from '../../hooks/useTheme';

const ThemeToggle: React.FC = () => {
  const { preference, resolvedTheme, cyclePreference } = useTheme();

  const icon =
    preference === 'system'
      ? <Laptop2 className="w-5 h-5" />
      : resolvedTheme === 'dark'
        ? <Moon className="w-5 h-5" />
        : <Sun className="w-5 h-5" />;

  const label =
    preference === 'system'
      ? '跟随系统'
      : resolvedTheme === 'dark'
        ? '深色模式'
        : '浅色模式';

  const badge =
    preference === 'system'
      ? 'AUTO'
      : resolvedTheme === 'dark'
        ? 'DARK'
        : 'LIGHT';

  return (
    <button
      type="button"
      onClick={cyclePreference}
      className="group flex items-center gap-3 px-4 py-2 rounded-lg bg-white/15 text-white border border-white/20 backdrop-blur shadow-sm hover:bg-white/25 transition-all dark:bg-slate-800/70 dark:text-slate-50 dark:border-slate-700 dark:hover:bg-slate-700"
      aria-label="切换深色模式"
    >
      <div className="flex items-center gap-2">
        <span className="p-2 rounded-md bg-white/20 group-hover:bg-white/30 transition-colors text-white dark:bg-slate-700 dark:text-slate-100">
          {icon}
        </span>
        <span className="text-sm font-semibold">{label}</span>
      </div>
      <span className="text-[10px] font-bold tracking-[0.2em] px-2 py-1 rounded bg-white/20 group-hover:bg-white/30 dark:bg-slate-700/80">
        {badge}
      </span>
    </button>
  );
};

export default ThemeToggle;

