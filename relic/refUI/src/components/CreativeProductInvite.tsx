import React from 'react';
import { motion } from 'motion/react';
import { Gift, Sparkles, X } from 'lucide-react';

interface CreativeProductInviteProps {
  onConfirm: () => void;
  onCancel: () => void;
}

export const CreativeProductInvite: React.FC<CreativeProductInviteProps> = ({ onConfirm, onCancel }) => {
  return (
    <motion.div 
      initial={{ scale: 0.9, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      className="my-4 p-6 bg-gradient-to-br from-gold/20 to-amber-50 rounded-3xl border border-gold/30 shadow-xl relative overflow-hidden"
    >
      <div className="absolute -top-4 -right-4 w-24 h-24 bg-gold/10 rounded-full blur-2xl" />
      
      <div className="relative z-10 space-y-4">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-gold text-white rounded-lg shadow-lg">
            <Gift size={20} />
          </div>
          <h3 className="font-bold text-lg text-amber-900">专属文创邀请</h3>
        </div>
        
        <p className="text-sm text-amber-800/80 leading-relaxed">
          基于我们刚才的精彩对话，我为您构思了一件独特的<strong>“灵境文创”</strong>。是否现在就由我为您绘制设计草图？
        </p>

        <div className="flex gap-3 pt-2">
          <button 
            onClick={onCancel}
            className="flex-1 py-2.5 rounded-xl text-sm font-bold text-amber-900/40 hover:bg-amber-100 transition-colors"
          >
            下次再说
          </button>
          <button 
            onClick={onConfirm}
            className="flex-2 py-2.5 bg-gold text-white rounded-xl text-sm font-bold shadow-lg shadow-gold/30 hover:bg-gold/90 transition-all flex items-center justify-center gap-2"
          >
            <Sparkles size={16} />
            立即开启创作
          </button>
        </div>
      </div>
    </motion.div>
  );
};
