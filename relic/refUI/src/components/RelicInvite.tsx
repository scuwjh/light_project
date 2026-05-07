import React from 'react';
import { motion } from 'motion/react';
import { UserPlus, Sparkles, X } from 'lucide-react';
import { Relic } from '../types';

interface RelicInviteProps {
  relic: Relic;
  onConfirm: () => void;
  onCancel: () => void;
}

export const RelicInvite: React.FC<RelicInviteProps> = ({ relic, onConfirm, onCancel }) => {
  return (
    <motion.div 
      initial={{ y: 20, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      className="my-4 p-5 bg-white rounded-3xl border-2 border-gold/20 shadow-lg relative overflow-hidden"
    >
      <div className="flex items-center gap-4">
        <div className="relative">
          <img 
            src={relic.avatar} 
            alt={relic.name} 
            className="w-14 h-14 rounded-2xl object-cover border border-gold/10"
            referrerPolicy="no-referrer"
          />
          <div className="absolute -top-1 -right-1 bg-gold text-white p-1 rounded-full shadow-sm">
            <Sparkles size={10} />
          </div>
        </div>
        
        <div className="flex-1 space-y-1">
          <h4 className="font-bold text-sm text-ink">邀请关联文物加入</h4>
          <p className="text-xs text-ink/50 leading-relaxed">
            检测到话题关联：<strong>{relic.name}</strong> 正在等待连线...
          </p>
        </div>
      </div>

      <div className="flex gap-2 mt-4">
        <button 
          onClick={onCancel}
          className="flex-1 py-2 rounded-xl text-xs font-bold text-ink/40 hover:bg-ink/5 transition-colors"
        >
          暂不邀请
        </button>
        <button 
          onClick={onConfirm}
          className="flex-2 py-2 bg-ink text-paper rounded-xl text-xs font-bold shadow-md hover:bg-ink/90 transition-all flex items-center justify-center gap-2"
        >
          <UserPlus size={14} />
          拉他进群
        </button>
      </div>
    </motion.div>
  );
};
