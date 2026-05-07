import React from 'react';
import ThemeToggle from './ThemeToggle';

interface MainLayoutProps {
  children: React.ReactNode;
}

const MainLayout: React.FC<MainLayoutProps> = ({ children }) => {
  return (
    <div className="min-h-screen bg-muted text-foreground dark:bg-slate-950 dark:text-slate-50 transition-colors duration-200">
      {/* 顶部导航栏 - 颜色块风格 */}
      <header className="relative overflow-hidden bg-primary text-white shadow-none dark:bg-slate-900">
        <div className="absolute inset-y-0 left-0 w-32 bg-white/10 transform -skew-x-6 dark:bg-white/5" aria-hidden />
        <div className="absolute -right-10 -top-10 h-32 w-32 bg-secondary/30 rounded-full dark:bg-secondary/20" aria-hidden />
        <div className="max-w-7xl mx-auto px-4 py-5 relative">
          <div className="flex items-center justify-between gap-6">
            <div className="flex items-center gap-3">
              <div className="h-11 w-11 rounded-md bg-white text-primary flex items-center justify-center font-extrabold tracking-tight dark:bg-slate-800 dark:text-white">
                OQ
              </div>
              <div>
                <p className="text-xs uppercase tracking-[0.2em] text-white/80 dark:text-white/60">Order Query</p>
                <h1 className="text-2xl font-extrabold tracking-tight leading-tight">
                  订单查询系统
                </h1>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <ThemeToggle />
            </div>
          </div>
        </div>
      </header>

      {/* 主内容区域 */}
      <main className="max-w-7xl mx-auto px-4 py-8 transition-colors duration-200">
        {children}
      </main>

      {/* 底部信息 */}
      <footer className="bg-foreground text-white mt-auto dark:bg-slate-900">
        <div className="max-w-7xl mx-auto px-4 py-4 text-xs uppercase tracking-wide text-center text-gray-200 dark:text-slate-200">
          <span className="text-gray-300 dark:text-slate-400">
            订单查询系统 · 时间显示为 UTC+8 时区
          </span>
        </div>
      </footer>
    </div>
  );
};

export default MainLayout;
