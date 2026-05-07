import React, { useState } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { X, Box, ChevronLeft, ChevronRight } from 'lucide-react';
import { Relic } from '../types';
import { cn } from '../lib/utils';

interface RelicProfileProps {
  relic: Relic;
  onClose: () => void;
}

export const RelicProfile: React.FC<RelicProfileProps> = ({ relic, onClose }) => {
  const [currentImageIndex, setCurrentImageIndex] = useState(0);

  const nextImage = () => {
    setCurrentImageIndex((prev) => (prev + 1) % relic.images.length);
  };

  const prevImage = () => {
    setCurrentImageIndex((prev) => (prev - 1 + relic.images.length) % relic.images.length);
  };

  return (
    <motion.div
      initial={{ y: '100%' }}
      animate={{ y: 0 }}
      exit={{ y: '100%' }}
      transition={{ type: 'spring', damping: 25, stiffness: 200 }}
      className="fixed inset-0 z-50 bg-paper flex flex-col overflow-hidden"
    >
      {/* Top Visual Area */}
      <div className="relative h-1/3 w-full bg-black overflow-hidden group">
        <AnimatePresence mode="wait">
          <motion.img
            key={currentImageIndex}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            src={relic.images[currentImageIndex]}
            alt={relic.name}
            className="w-full h-full object-cover opacity-80"
            referrerPolicy="no-referrer"
          />
        </AnimatePresence>
        
        {/* Navigation Arrows */}
        {relic.images.length > 1 && (
          <>
            <button 
              onClick={prevImage}
              className="absolute left-4 top-1/2 -translate-y-1/2 p-2 rounded-full bg-black/20 text-white backdrop-blur-sm hover:bg-black/40 transition-colors"
            >
              <ChevronLeft size={20} />
            </button>
            <button 
              onClick={nextImage}
              className="absolute right-4 top-1/2 -translate-y-1/2 p-2 rounded-full bg-black/20 text-white backdrop-blur-sm hover:bg-black/40 transition-colors"
            >
              <ChevronRight size={20} />
            </button>
          </>
        )}

        {/* 3D Button */}
        <button className="absolute top-4 right-4 flex items-center gap-2 px-3 py-1.5 bg-gold/90 text-white rounded-full text-xs font-medium shadow-lg backdrop-blur-sm hover:bg-gold transition-colors">
          <Box size={14} />
          3D 鉴赏
        </button>

        {/* Close Button */}
        <button 
          onClick={onClose}
          className="absolute top-4 left-4 p-2 rounded-full bg-white/10 text-white backdrop-blur-sm hover:bg-white/20 transition-colors"
        >
          <X size={20} />
        </button>

        {/* Image Indicators */}
        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 flex gap-1.5">
          {relic.images.map((_, i) => (
            <div 
              key={i}
              className={cn(
                "w-1.5 h-1.5 rounded-full transition-all",
                i === currentImageIndex ? "bg-white w-4" : "bg-white/40"
              )}
            />
          ))}
        </div>
      </div>

      {/* Content Area */}
      <div className="flex-1 overflow-y-auto px-6 py-8">
        <div className="flex items-center gap-3 mb-4">
          <div className="relative">
            <img 
              src={relic.avatar} 
              alt={relic.name} 
              className="w-16 h-16 rounded-2xl object-cover border-2 border-gold/20"
              referrerPolicy="no-referrer"
            />
            <div className={cn(
              "absolute -bottom-1 -right-1 w-4 h-4 rounded-full border-2 border-paper",
              relic.status === 'active' ? "bg-emerald-500" : "bg-zinc-400"
            )} />
          </div>
          <div>
            <h1 className="text-3xl font-bold tracking-tight">{relic.name}</h1>
            <p className="text-sm text-ink/60 font-medium">{relic.period} | {relic.location}</p>
          </div>
        </div>

        {/* Signature */}
        <div className="relative mb-8 p-4 bg-gold/5 rounded-2xl border border-gold/10 italic text-ink/80">
          <span className="absolute -top-3 left-4 text-4xl text-gold/20 font-serif">“</span>
          <p className="relative z-10 pl-2">{relic.signature}</p>
          <span className="absolute -bottom-6 right-4 text-4xl text-gold/20 font-serif">”</span>
        </div>

        {/* Description Section */}
        <section className="space-y-4">
          <h2 className="text-lg font-bold border-b border-ink/10 pb-2 flex items-center gap-2">
            <span className="w-1 h-4 bg-gold rounded-full" />
            文物概览
          </h2>
          <p className="text-sm leading-relaxed text-ink/70">
            {relic.description}
          </p>
        </section>

        {/* Personality Section */}
        <section className="mt-8 space-y-4">
          <h2 className="text-lg font-bold border-b border-ink/10 pb-2 flex items-center gap-2">
            <span className="w-1 h-4 bg-gold rounded-full" />
            性格档案
          </h2>
          <div className="p-4 bg-white/50 rounded-xl border border-ink/5 text-sm text-ink/60">
            {relic.personality}
          </div>
        </section>
      </div>

      {/* Footer Action */}
      <div className="p-6 border-t border-ink/5 bg-white/30 backdrop-blur-md">
        <button 
          onClick={onClose}
          className="w-full py-4 bg-ink text-paper rounded-2xl font-bold tracking-widest hover:bg-ink/90 transition-all active:scale-[0.98]"
        >
          返回对话
        </button>
      </div>
    </motion.div>
  );
};
