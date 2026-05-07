import React, { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { 
  Camera, 
  Send, 
  Users, 
  Image as ImageIcon, 
  Volume2, 
  Plus, 
  X,
  Sparkles,
  History,
  Info,
  Heart
} from 'lucide-react';
import { RELICS, Relic, identifyRelic, generateRelicResponse } from './services/geminiService';

interface Message {
  id: string;
  role: 'user' | 'model';
  sender: string;
  text: string;
  timestamp: Date;
  relicId?: string;
  isSystem?: boolean;
}

export default function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputText, setInputText] = useState('');
  const [activeRelics, setActiveRelics] = useState<Relic[]>([]);
  const [isIdentifying, setIsIdentifying] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [suggestedRelic, setSuggestedRelic] = useState<{id: string, name: string, reason: string} | null>(null);
  const [isTTSEnabled, setIsTTSEnabled] = useState(false);
  const [selectedRelicForDetail, setSelectedRelicForDetail] = useState<Relic | null>(null);
  const [showMentionMenu, setShowMentionMenu] = useState(false);
  const [generatedProduct, setGeneratedProduct] = useState<{name: string, image: string, description: string} | null>(null);
  const [relicLikes, setRelicLikes] = useState<Record<string, number>>({});
  
  const chatEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    setInputText(value);
    
    // Simple @ detection: if the last character is @ or we are in a mention state
    if (value.endsWith('@')) {
      setShowMentionMenu(true);
    } else if (!value.includes('@') || value.endsWith(' ')) {
      setShowMentionMenu(false);
    }
  };

  const handleMentionSelect = (relic: Relic) => {
    const lastAtIndex = inputText.lastIndexOf('@');
    const newValue = inputText.substring(0, lastAtIndex) + `@${relic.name} `;
    setInputText(newValue);
    setShowMentionMenu(false);
  };

  const handleSendMessage = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!inputText.trim() || activeRelics.length === 0) return;

    const userMsg: Message = {
      id: Date.now().toString(),
      role: 'user',
      sender: '我',
      text: inputText,
      timestamp: new Date()
    };

    setMessages(prev => [...prev, userMsg]);
    setInputText('');
    setIsTyping(true);

    try {
      // For now, let the primary relic respond
      const primaryRelic = activeRelics[0];
      const history = messages
        .filter(m => !m.isSystem)
        .map(m => ({
          role: m.role,
          parts: [{ text: m.text }]
        }));

      const response = await generateRelicResponse(
        primaryRelic,
        history,
        inputText,
        activeRelics.slice(1)
      );

      if (response) {
        // Check for suggestions
        const suggestionMatch = response.match(/\[SUGGEST_RELIC: (.*?)\]/);
        const productMatch = response.match(/\[GENERATE_PRODUCT: (.*?)\]/);
        
        let cleanResponse = response
          .replace(/\[SUGGEST_RELIC: .*?\]/g, '')
          .replace(/\[GENERATE_PRODUCT: .*?\]/g, '')
          .trim();
        
        if (suggestionMatch) {
          try {
            const suggestion = JSON.parse(suggestionMatch[1]);
            setSuggestedRelic(suggestion);
          } catch (e) {
            console.error("Failed to parse suggestion", e);
          }
        }

        if (productMatch) {
          try {
            const product = JSON.parse(productMatch[1]);
            setGeneratedProduct({
              ...product,
              image: `https://picsum.photos/seed/${product.name}/800/800`
            });
          } catch (e) {
            console.error("Failed to parse product", e);
          }
        }

        const modelMsg: Message = {
          id: (Date.now() + 1).toString(),
          role: 'model',
          sender: primaryRelic.name,
          text: cleanResponse,
          timestamp: new Date(),
          relicId: primaryRelic.id
        };
        setMessages(prev => [...prev, modelMsg]);

        if (isTTSEnabled) {
          const utterance = new SpeechSynthesisUtterance(cleanResponse);
          utterance.lang = 'zh-CN';
          window.speechSynthesis.speak(utterance);
        }
      }
    } catch (error) {
      console.error("Chat error:", error);
    } finally {
      setIsTyping(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsIdentifying(true);
    const reader = new FileReader();
    reader.onloadend = async () => {
      const base64 = reader.result as string;
      try {
        const name = await identifyRelic(base64);
        // Find matching relic or use a default one for demo
        const matchedRelic = Object.values(RELICS).find(r => name.includes(r.name)) || RELICS["yxgjj"];
        
        if (!activeRelics.find(r => r.id === matchedRelic.id)) {
          setActiveRelics([matchedRelic]);
          setMessages([{
            id: 'init',
            role: 'model',
            sender: matchedRelic.name,
            text: `你好，我是${matchedRelic.name}。很高兴能与你跨越时空相见。你想了解关于我的什么故事？`,
            timestamp: new Date(),
            relicId: matchedRelic.id
          }]);
        }
      } catch (err) {
        console.error("Identification failed", err);
      } finally {
        setIsIdentifying(false);
      }
    };
    reader.readAsDataURL(file);
  };

  const addRelicToChat = (id: string) => {
    const relic = RELICS[id];
    if (relic && !activeRelics.find(r => r.id === id)) {
      setActiveRelics(prev => [...prev, relic]);
      setMessages(prev => [...prev, {
        id: Date.now().toString(),
        role: 'model',
        sender: '系统',
        text: `${relic.name} 已加入群聊`,
        timestamp: new Date(),
        isSystem: true
      }]);
      setSuggestedRelic(null);
    }
  };

  return (
    <div className="flex flex-col h-screen max-w-4xl mx-auto bg-heritage-paper shadow-2xl border-x border-heritage-gold/20">
      {/* Header */}
      <header className="p-6 border-b border-heritage-gold/30 bg-white/50 backdrop-blur-md flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold serif text-heritage-red tracking-tight flex items-center gap-2">
            <History className="w-6 h-6" />
            RelicTalk · 文物灵动
          </h1>
          <p className="text-xs text-heritage-ink/60 uppercase tracking-widest mt-1">AI-Native Heritage Interaction</p>
        </div>
        <div className="flex gap-2">
          <button 
            onClick={() => fileInputRef.current?.click()}
            className="p-3 rounded-full bg-heritage-red text-white hover:bg-heritage-red/90 transition-all shadow-lg shadow-heritage-red/20 flex items-center gap-2 px-5"
          >
            <Camera className="w-5 h-5" />
            <span className="font-medium">识别文物</span>
          </button>
          <input 
            type="file" 
            ref={fileInputRef} 
            onChange={handleFileUpload} 
            className="hidden" 
            accept="image/*"
          />
        </div>
      </header>

      {/* Main Chat Area */}
      <main className="flex-1 overflow-hidden flex flex-col relative">
        {activeRelics.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center p-10 text-center space-y-6">
            <div className="w-24 h-24 bg-heritage-gold/10 rounded-full flex items-center justify-center">
              <Sparkles className="w-12 h-12 text-heritage-gold" />
            </div>
            <div className="max-w-md">
              <h2 className="text-xl font-bold serif mb-2">开启你的时空对话</h2>
              <p className="text-heritage-ink/60">
                点击上方“识别文物”按钮，上传一张文物照片，或者从下方推荐中选择一个开始聊天。
              </p>
            </div>
            <div className="grid grid-cols-2 gap-4 w-full max-w-md">
              {Object.values(RELICS).map(relic => (
                <button
                  key={relic.id}
                  onClick={() => {
                    setActiveRelics([relic]);
                    setMessages([{
                      id: 'init',
                      role: 'model',
                      sender: relic.name,
                      text: `你好，我是${relic.name}。很高兴能与你跨越时空相见。`,
                      timestamp: new Date(),
                      relicId: relic.id
                    }]);
                  }}
                  className="p-4 rounded-xl border border-heritage-gold/20 bg-white hover:border-heritage-red/40 transition-all text-left group"
                >
                  <img src={relic.avatar} alt={relic.name} className="w-10 h-10 rounded-full mb-3 grayscale group-hover:grayscale-0 transition-all" />
                  <div className="font-bold serif">{relic.name}</div>
                  <div className="text-xs text-heritage-ink/50">{relic.dynasty}</div>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            {/* Active Relics Bar */}
            <div className="px-6 py-3 bg-heritage-gold/5 border-b border-heritage-gold/10 flex items-center gap-3 overflow-x-auto no-scrollbar">
              <Users className="w-4 h-4 text-heritage-gold shrink-0" />
              {activeRelics.map(relic => (
                <div key={relic.id} className="flex items-center gap-2 bg-white px-3 py-1.5 rounded-full border border-heritage-gold/20 shrink-0">
                  <img src={relic.avatar} alt={relic.name} className="w-5 h-5 rounded-full" />
                  <span className="text-sm font-medium serif">{relic.name}</span>
                  {activeRelics.length > 1 && (
                    <button 
                      onClick={() => setActiveRelics(prev => prev.filter(r => r.id !== relic.id))}
                      className="hover:text-heritage-red"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  )}
                </div>
              ))}
            </div>

            {/* Messages */}
            <div className="flex-1 overflow-y-auto p-6 space-y-6 chat-scroll">
              {messages.map((msg) => (
                <motion.div
                  key={msg.id}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div className={`max-w-[80%] ${msg.isSystem ? 'w-full text-center' : ''}`}>
                    {msg.isSystem ? (
                      <span className="text-xs bg-heritage-gold/10 text-heritage-gold px-3 py-1 rounded-full uppercase tracking-widest font-bold">
                        {msg.text}
                      </span>
                    ) : (
                      <div className={`flex gap-3 ${msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'}`}>
                        {msg.role === 'model' && (
                          <button 
                            onClick={() => setSelectedRelicForDetail(RELICS[msg.relicId!])}
                            className="w-10 h-10 rounded-full bg-heritage-gold/20 flex-shrink-0 overflow-hidden border border-heritage-gold/30 hover:scale-110 transition-transform"
                          >
                            <img src={RELICS[msg.relicId!]?.avatar} alt={msg.sender} />
                          </button>
                        )}
                        <div className="space-y-1">
                          <div className={`text-[10px] font-bold uppercase tracking-tighter text-heritage-ink/40 ${msg.role === 'user' ? 'text-right' : 'text-left'}`}>
                            {msg.sender} · {msg.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                          </div>
                          <div className={`p-4 rounded-2xl shadow-sm ${
                            msg.role === 'user' 
                              ? 'bg-heritage-red text-white rounded-tr-none' 
                              : 'bg-white border border-heritage-gold/20 rounded-tl-none text-heritage-ink'
                          }`}>
                            <p className="leading-relaxed whitespace-pre-wrap">{msg.text}</p>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                </motion.div>
              ))}
              {isTyping && (
                <div className="flex justify-start">
                  <div className="bg-white border border-heritage-gold/20 p-4 rounded-2xl rounded-tl-none flex gap-1">
                    <motion.div animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1 }} className="w-1.5 h-1.5 bg-heritage-gold rounded-full" />
                    <motion.div animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1, delay: 0.2 }} className="w-1.5 h-1.5 bg-heritage-gold rounded-full" />
                    <motion.div animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1, delay: 0.4 }} className="w-1.5 h-1.5 bg-heritage-gold rounded-full" />
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            {/* Suggestion Overlay */}
            <AnimatePresence>
              {suggestedRelic && (
                <motion.div 
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 20 }}
                  className="absolute bottom-24 left-6 right-6 bg-white border-2 border-heritage-gold p-4 rounded-2xl shadow-2xl z-10"
                >
                  <div className="flex justify-between items-start mb-2">
                    <div className="flex items-center gap-2 text-heritage-gold font-bold serif">
                      <Plus className="w-5 h-5" />
                      文物联动建议
                    </div>
                    <button onClick={() => setSuggestedRelic(null)} className="text-heritage-ink/30 hover:text-heritage-red">
                      <X className="w-5 h-5" />
                    </button>
                  </div>
                  <p className="text-sm text-heritage-ink/70 mb-4">
                    <span className="font-bold text-heritage-ink">{activeRelics[0]?.name}</span> 提议邀请 <span className="font-bold text-heritage-red">{suggestedRelic.name}</span> 加入对话：
                    <br />
                    <span className="italic">“{suggestedRelic.reason}”</span>
                  </p>
                  <button 
                    onClick={() => addRelicToChat(suggestedRelic.id)}
                    className="w-full py-3 bg-heritage-gold text-white font-bold rounded-xl hover:bg-heritage-gold/90 transition-all flex items-center justify-center gap-2"
                  >
                    邀请加入群聊
                  </button>
                </motion.div>
              )}
            </AnimatePresence>
          </>
        )}
      </main>

      {/* Input Area */}
      <footer className="p-6 bg-white border-t border-heritage-gold/30 relative">
        {/* Mention Menu */}
        <AnimatePresence>
          {showMentionMenu && (
            <motion.div
              initial={{ opacity: 0, y: 10, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.95 }}
              className="absolute bottom-full left-6 right-6 mb-2 bg-white rounded-2xl shadow-2xl border border-heritage-gold/30 overflow-hidden z-20"
            >
              <div className="p-3 border-b border-heritage-gold/10 bg-heritage-gold/5">
                <span className="text-[10px] font-bold uppercase tracking-widest text-heritage-gold flex items-center gap-2">
                  <Users className="w-3 h-3" /> 提及文物加入对话
                </span>
              </div>
              <div className="max-h-60 overflow-y-auto chat-scroll">
                {Object.values(RELICS).map((relic) => (
                  <button
                    key={relic.id}
                    onClick={() => handleMentionSelect(relic)}
                    className="w-full p-4 flex items-center gap-4 hover:bg-heritage-gold/5 transition-colors text-left border-b border-heritage-gold/5 last:border-0 group"
                  >
                    <div className="w-12 h-12 rounded-full overflow-hidden border border-heritage-gold/20 shrink-0 group-hover:border-heritage-red/40 transition-colors">
                      <img src={relic.avatar} alt={relic.name} className="w-full h-full object-cover" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-bold serif text-heritage-ink">{relic.name}</span>
                        <span className="text-[10px] px-1.5 py-0.5 bg-heritage-gold/10 text-heritage-gold rounded uppercase">{relic.dynasty}</span>
                      </div>
                      <p className="text-xs text-heritage-ink/50 truncate mt-0.5 italic">
                        “{relic.signature}”
                      </p>
                    </div>
                    <Plus className="w-4 h-4 text-heritage-gold opacity-0 group-hover:opacity-100 transition-opacity" />
                  </button>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        <form onSubmit={handleSendMessage} className="flex gap-3">
          <div className="flex-1 relative">
            <input
              type="text"
              value={inputText}
              onChange={handleInputChange}
              placeholder={activeRelics.length > 0 ? "输入 @ 提及文物..." : "请先选择或识别文物"}
              disabled={activeRelics.length === 0}
              className="w-full pl-5 pr-12 py-4 bg-heritage-paper/50 border border-heritage-gold/30 rounded-2xl focus:outline-none focus:ring-2 focus:ring-heritage-red/20 focus:border-heritage-red/40 transition-all"
            />
            <div className="absolute right-4 top-1/2 -translate-y-1/2 flex gap-2 text-heritage-ink/30">
              <button type="button" className="hover:text-heritage-red transition-colors">
                <ImageIcon className="w-5 h-5" />
              </button>
              <button 
                type="button" 
                onClick={() => setIsTTSEnabled(!isTTSEnabled)}
                className={`transition-colors ${isTTSEnabled ? 'text-heritage-red' : 'hover:text-heritage-red'}`}
              >
                <Volume2 className="w-5 h-5" />
              </button>
            </div>
          </div>
          <button
            type="submit"
            disabled={!inputText.trim() || activeRelics.length === 0}
            className="p-4 bg-heritage-red text-white rounded-2xl hover:bg-heritage-red/90 disabled:opacity-50 disabled:cursor-not-allowed transition-all shadow-lg shadow-heritage-red/20"
          >
            <Send className="w-6 h-6" />
          </button>
        </form>
        <div className="mt-4 flex justify-center gap-6">
          <button className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-widest text-heritage-ink/40 hover:text-heritage-red transition-colors">
            <Info className="w-3 h-3" /> 文物详情
          </button>
          <button className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-widest text-heritage-ink/40 hover:text-heritage-red transition-colors">
            <Sparkles className="w-3 h-3" /> 风格设置
          </button>
        </div>
      </footer>

      {/* Loading Overlay for Identification */}
      <AnimatePresence>
        {isIdentifying && (
          <motion.div 
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-heritage-ink/80 backdrop-blur-sm z-50 flex flex-col items-center justify-center text-white"
          >
            <div className="relative w-32 h-32 mb-8">
              <motion.div 
                animate={{ rotate: 360 }}
                transition={{ repeat: Infinity, duration: 4, ease: "linear" }}
                className="absolute inset-0 border-4 border-heritage-gold/20 rounded-full"
              />
              <motion.div 
                animate={{ rotate: -360 }}
                transition={{ repeat: Infinity, duration: 2, ease: "linear" }}
                className="absolute inset-0 border-t-4 border-heritage-gold rounded-full"
              />
              <div className="absolute inset-0 flex items-center justify-center">
                <Camera className="w-10 h-10 text-heritage-gold" />
              </div>
            </div>
            <h2 className="text-2xl font-bold serif mb-2">正在辨识古物...</h2>
            <p className="text-white/60">跨越千年的记忆正在苏醒</p>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Relic Detail Overlay */}
      <AnimatePresence>
        {selectedRelicForDetail && (
          <RelicDetail 
            relic={selectedRelicForDetail} 
            isActive={activeRelics.some(r => r.id === selectedRelicForDetail.id)}
            likes={relicLikes[selectedRelicForDetail.id] || 0}
            onLike={() => setRelicLikes(prev => ({ ...prev, [selectedRelicForDetail.id]: (prev[selectedRelicForDetail.id] || 0) + 1 }))}
            onClose={() => setSelectedRelicForDetail(null)} 
          />
        )}
      </AnimatePresence>

      {/* Creative Product Notification */}
      <AnimatePresence>
        {generatedProduct && (
          <motion.div
            initial={{ opacity: 0, x: 100 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 100 }}
            className="fixed top-24 right-6 z-40 bg-white rounded-2xl shadow-2xl border-2 border-heritage-gold p-4 flex items-center gap-4 max-w-xs cursor-pointer hover:scale-105 transition-transform"
            onClick={() => {/* Open product detail - for now just clear */}}
          >
            <div className="w-16 h-16 rounded-xl overflow-hidden bg-heritage-paper shrink-0 border border-heritage-gold/20">
              <img src={generatedProduct.image} alt={generatedProduct.name} className="w-full h-full object-cover" />
            </div>
            <div className="flex-1">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-bold text-heritage-gold uppercase tracking-widest">灵感迸发</span>
                <button onClick={(e) => { e.stopPropagation(); setGeneratedProduct(null); }} className="text-heritage-ink/20 hover:text-heritage-red">
                  <X className="w-4 h-4" />
                </button>
              </div>
              <h4 className="text-sm font-bold serif text-heritage-ink mt-1">专属文创已生成</h4>
              <p className="text-[10px] text-heritage-ink/50 mt-0.5 line-clamp-1">{generatedProduct.name}</p>
              <button 
                onClick={() => alert(`查看文创：${generatedProduct.name}\n${generatedProduct.description}`)}
                className="mt-2 text-[10px] font-bold text-heritage-red underline underline-offset-2"
              >
                立即查看
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function RelicDetail({ relic, isActive, likes, onLike, onClose }: { relic: Relic, isActive: boolean, likes: number, onLike: () => void, onClose: () => void }) {
  const [currentDetailIndex, setCurrentDetailIndex] = useState(0);
  const [isLiking, setIsLiking] = useState(false);

  const handleLike = () => {
    setIsLiking(true);
    onLike();
    setTimeout(() => setIsLiking(false), 500);
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-heritage-ink/60 backdrop-blur-md"
      onClick={onClose}
    >
      <motion.div
        initial={{ scale: 0.9, y: 20 }}
        animate={{ scale: 1, y: 0 }}
        exit={{ scale: 0.9, y: 20 }}
        className="bg-heritage-paper w-full max-w-lg rounded-3xl overflow-hidden shadow-2xl border border-heritage-gold/30"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Visual Area */}
        <div className="relative h-[33vh] bg-heritage-ink">
          <div className="absolute inset-0 flex transition-transform duration-500" style={{ transform: `translateX(-${currentDetailIndex * 100}%)` }}>
            {relic.details.map((url, i) => (
              <img key={i} src={url} alt={`${relic.name} detail ${i}`} className="w-full h-full object-cover shrink-0" />
            ))}
          </div>
          
          {/* Gallery Controls */}
          <div className="absolute bottom-4 left-1/2 -translate-x-1/2 flex gap-1.5">
            {relic.details.map((_, i) => (
              <button 
                key={i} 
                onClick={() => setCurrentDetailIndex(i)}
                className={`w-1.5 h-1.5 rounded-full transition-all ${i === currentDetailIndex ? 'bg-heritage-gold w-4' : 'bg-white/40'}`}
              />
            ))}
          </div>

          {/* 3D Button */}
          <button className="absolute top-4 right-4 bg-white/20 backdrop-blur-md border border-white/30 text-white text-[10px] font-bold uppercase tracking-widest px-3 py-1.5 rounded-full flex items-center gap-1.5 hover:bg-white/30 transition-all">
            <Sparkles className="w-3 h-3" />
            3D 鉴赏
          </button>

          {/* Close Button */}
          <button onClick={onClose} className="absolute top-4 left-4 p-2 bg-black/20 backdrop-blur-md rounded-full text-white hover:bg-black/40 transition-all">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* ID Card Content */}
        <div className="p-8 space-y-6">
          <div className="flex justify-between items-start">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <h2 className="text-3xl font-bold serif text-heritage-red">{relic.name}</h2>
                <span className={`flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest ${isActive ? 'text-emerald-600' : 'text-heritage-ink/30'}`}>
                  {isActive ? '🟢 活跃中' : '⚪ 未加入'}
                </span>
              </div>
              <p className="text-sm font-medium text-heritage-gold tracking-wide uppercase">
                {relic.dynasty} | {relic.location}
              </p>
            </div>
          </div>

          <div className="relative py-6 px-8 bg-heritage-gold/5 rounded-2xl border-l-4 border-heritage-gold">
            <span className="absolute -top-3 left-6 text-4xl text-heritage-gold/20 serif">“</span>
            <p className="text-lg serif italic text-heritage-ink/80 leading-relaxed">
              {relic.signature}
            </p>
            <span className="absolute -bottom-8 right-6 text-4xl text-heritage-gold/20 serif">”</span>
          </div>

          <div className="space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-widest text-heritage-ink/40 flex items-center gap-2">
              <Info className="w-3 h-3" /> 文物志
            </h3>
            <p className="text-sm text-heritage-ink/70 leading-relaxed">
              {relic.description}
            </p>
          </div>

          <div className="pt-4 flex gap-3">
            <button 
              onClick={onClose}
              className="flex-1 py-4 bg-heritage-red text-white rounded-xl font-bold hover:bg-heritage-red/90 transition-all shadow-lg shadow-heritage-red/20"
            >
              返回对话
            </button>
            <button 
              onClick={handleLike}
              className={`p-4 border border-heritage-gold/30 rounded-xl transition-all flex items-center gap-2 ${likes > 0 ? 'text-heritage-red border-heritage-red/30 bg-heritage-red/5' : 'text-heritage-gold hover:bg-heritage-gold/5'}`}
            >
              <motion.div animate={isLiking ? { scale: [1, 1.5, 1] } : {}}>
                <Heart className={`w-6 h-6 ${likes > 0 ? 'fill-current' : ''}`} />
              </motion.div>
              {likes > 0 && <span className="font-bold text-sm">{likes}</span>}
            </button>
            <button className="p-4 border border-heritage-gold/30 text-heritage-gold rounded-xl hover:bg-heritage-gold/5 transition-all">
              <Volume2 className="w-6 h-6" />
            </button>
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
}
