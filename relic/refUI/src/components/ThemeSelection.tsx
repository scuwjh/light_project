import React from 'react';
import { motion } from 'motion/react';
import { MessageSquare, History, Sparkles, Sword } from 'lucide-react';

interface ThemeSelectionProps {
  onSelect: (theme: string) => void;
}

const THEMES = [
  { id: 'history', name: '历史渊源', icon: History, color: 'bg-blue-500', desc: '探索文物的时代背景与流传故事' },
  { id: 'craft', name: '工艺解密', icon: Sword, color: 'bg-amber-600', desc: '深入了解古代工匠的精湛技艺' },
  { id: 'culture', name: '文化内涵', icon: Sparkles, color: 'bg-purple-500', desc: '解读文物背后的礼仪与精神世界' },
  { id: 'chat', name: '随心闲聊', icon: MessageSquare, color: 'bg-emerald-500', desc: '与文物跨越时空的自由对话' },
];

export const ThemeSelection: React.FC<ThemeSelectionProps> = ({ onSelect }) => {
  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-6 bg-paper/95 backdrop-blur-md">
      <div className="w-full max-w-md space-y-8">
        <div className="text-center space-y-2">
          <h2 className="text-3xl font-bold font-serif">选择对话主题</h2>
          <p className="text-ink/60">请选择您最感兴趣的方向，开启探索之旅</p>
        </div>

        <div className="grid gap-4">
          {THEMES.map((theme, idx) => (
            <motion.button
              key={theme.id}
              initial={{ x: -20, opacity: 0 }}
              animate={{ x: 0, opacity: 1 }}
              transition={{ delay: idx * 0.1 }}
              onClick={() => onSelect(theme.name)}
              className="flex items-center gap-4 p-4 bg-white rounded-2xl border border-ink/5 shadow-sm hover:shadow-md hover:border-gold/30 transition-all text-left group"
            >
              <div className={`p-3 rounded-xl ${theme.color} text-white shadow-inner`}>
                <theme.icon size={24} />
              </div>
              <div className="flex-1">
                <h3 className="font-bold text-lg group-hover:text-gold transition-colors">{theme.name}</h3>
                <p className="text-xs text-ink/50">{theme.desc}</p>
              </div>
            </motion.button>
          ))}
        </div>
      </div>
    </div>
  );
};
