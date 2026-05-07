import React from 'react';
import { motion } from 'motion/react';
import { Check, Info } from 'lucide-react';
import { Relic } from '../types';

interface IdentificationConfirmProps {
  relic: Relic;
  onConfirm: () => void;
  onCancel: () => void;
}

export const IdentificationConfirm: React.FC<IdentificationConfirmProps> = ({ relic, onConfirm, onCancel }) => {
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-6 bg-black/60 backdrop-blur-sm">
      <motion.div 
        initial={{ scale: 0.9, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        className="bg-paper w-full max-w-md rounded-3xl overflow-hidden shadow-2xl"
      >
        <div className="relative h-48">
          <img 
            src={relic.images[0]} 
            alt={relic.name} 
            className="w-full h-full object-cover"
            referrerPolicy="no-referrer"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-paper via-transparent to-transparent" />
          <div className="absolute bottom-4 left-6">
            <span className="px-2 py-1 bg-gold text-white text-[10px] font-bold rounded uppercase tracking-wider mb-2 inline-block">
              识别成功
            </span>
            <h2 className="text-2xl font-bold">{relic.name}</h2>
          </div>
        </div>

        <div className="px-6 py-4 space-y-4">
          <div className="flex items-start gap-3 p-3 bg-white/50 rounded-xl border border-ink/5">
            <Info className="text-gold shrink-0 mt-0.5" size={18} />
            <div className="text-sm">
              <p className="font-bold text-ink/80">{relic.period}</p>
              <p className="text-ink/60">{relic.location}</p>
            </div>
          </div>
          
          <p className="text-sm text-ink/70 leading-relaxed line-clamp-3">
            {relic.description}
          </p>
        </div>

        <div className="p-6 flex gap-3">
          <button 
            onClick={onCancel}
            className="flex-1 py-3 border border-ink/10 rounded-xl text-sm font-bold text-ink/60 hover:bg-ink/5 transition-colors"
          >
            重新拍摄
          </button>
          <button 
            onClick={onConfirm}
            className="flex-1 py-3 bg-gold text-white rounded-xl text-sm font-bold shadow-lg shadow-gold/20 hover:bg-gold/90 transition-all flex items-center justify-center gap-2"
          >
            <Check size={18} />
            确认开启对话
          </button>
        </div>
      </motion.div>
    </div>
  );
};
