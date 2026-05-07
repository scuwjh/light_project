import React, { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { 
  Camera, 
  Send, 
  Plus, 
  Users, 
  Image as ImageIcon, 
  Mic, 
  ChevronLeft,
  MoreHorizontal,
  Sparkles,
  AtSign
} from 'lucide-react';
import { Relic, Message, MOCK_RELICS } from './types';
import { RelicProfile } from './components/RelicProfile';
import { IdentificationConfirm } from './components/IdentificationConfirm';
import { ThemeSelection } from './components/ThemeSelection';
import { CreativeProductInvite } from './components/CreativeProductInvite';
import { RelicInvite } from './components/RelicInvite';
import { cn } from './lib/utils';
import { GoogleGenAI } from "@google/genai";

const ai = new GoogleGenAI({ apiKey: process.env.GEMINI_API_KEY });

export default function App() {
  const [step, setStep] = useState<'home' | 'identifying' | 'confirming' | 'theme_select' | 'chatting'>('home');
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputText, setInputText] = useState('');
  const [activeRelics, setActiveRelics] = useState<Relic[]>([]);
  const [selectedRelic, setSelectedRelic] = useState<Relic | null>(null);
  const [showProfile, setShowProfile] = useState<Relic | null>(null);
  const [isTyping, setIsTyping] = useState<string | null>(null); // senderId of typing relic
  const [pendingInvite, setPendingInvite] = useState<Relic | null>(null);
  
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isTyping]);

  const handleIdentify = () => {
    setStep('identifying');
    setTimeout(() => {
      setSelectedRelic(MOCK_RELICS['goujian-sword']);
      setStep('confirming');
    }, 2000);
  };

  const handleConfirmRelic = () => {
    setStep('theme_select');
  };

  const handleThemeSelect = (theme: string) => {
    if (!selectedRelic) return;
    
    setActiveRelics([selectedRelic]);
    setStep('chatting');
    
    const initialMessage: Message = {
      id: Date.now().toString(),
      senderId: selectedRelic.id,
      senderName: selectedRelic.name,
      content: `后生，本王乃${selectedRelic.name}。既然你想聊聊“${theme}”，那本王就破例带你见识见识什么叫真正的王者之器。你对本王哪一点最感兴趣？`,
      type: 'text',
      timestamp: Date.now(),
    };
    setMessages([initialMessage]);
  };

  const handleSendMessage = async () => {
    if (!inputText.trim() || activeRelics.length === 0) return;

    const userMsg: Message = {
      id: Date.now().toString(),
      senderId: 'user',
      senderName: '我',
      content: inputText,
      type: 'text',
      timestamp: Date.now(),
    };

    setMessages(prev => [...prev, userMsg]);
    setInputText('');
    
    // Logic to decide which relic responds
    const respondingRelic = activeRelics[0]; // Simple logic for now
    setIsTyping(respondingRelic.id);

    try {
      setTimeout(() => {
        let content = "";
        const isGroup = activeRelics.length > 1;
        
        if (respondingRelic.id === 'goujian-sword') {
          content = isGroup 
            ? `@${activeRelics[1].name} 你可拉倒吧，就你那钝头矛也敢在后生面前显摆？本王这叫千年不腐，你那顶多叫生锈得慢点。凡人，你评评理，谁更顶？`
            : "呵，凡人，你眼光不错。本王诞生于吴越争霸的血火之中，这身菱形花纹可是当时的顶级黑科技。想当年，本王的主人勾践就是靠着这股狠劲儿卧薪尝胆的。你听说过那个姓夫差的家伙吗？";
        } else {
          content = `@${activeRelics[0].name} 勾践老儿，你又在吹牛了！后生别听他的，我这矛尖的穿透力才是硬道理。咱们出土的地方都挨着，谁不知道谁啊？`;
        }

        const response: Message = {
          id: (Date.now() + 1).toString(),
          senderId: respondingRelic.id,
          senderName: respondingRelic.name,
          content: content,
          type: 'text',
          timestamp: Date.now(),
        };
        setMessages(prev => [...prev, response]);
        setIsTyping(null);

        // Trigger invitation logic
        if (!isGroup && respondingRelic.relatedRelicId && !pendingInvite) {
          if (inputText.includes('对手') || inputText.includes('谁更厉害') || Math.random() > 0.6) {
            setPendingInvite(MOCK_RELICS[respondingRelic.relatedRelicId]);
          }
        }
      }, 1500);
    } catch (error) {
      console.error(error);
      setIsTyping(null);
    }
  };

  const handleAddRelic = (relic: Relic) => {
    if (!activeRelics.find(r => r.id === relic.id)) {
      setActiveRelics(prev => [...prev, { ...relic, status: 'active' }]);
      const systemMsg: Message = {
        id: Date.now().toString(),
        senderId: 'system',
        senderName: '系统',
        content: `【${relic.name}】已被拉入群聊`,
        type: 'system',
        timestamp: Date.now(),
      };
      setMessages(prev => [...prev, systemMsg]);
      setPendingInvite(null);

      // New relic speaks immediately
      setIsTyping(relic.id);
      setTimeout(() => {
        const joinMsg: Message = {
          id: Date.now().toString(),
          senderId: relic.id,
          senderName: relic.name,
          content: `@${activeRelics[0].name} 哟，勾践老儿，又在背后编排我呢？家人们谁懂啊，这把老古董剑整天就知道显摆他那点花纹。`,
          type: 'text',
          timestamp: Date.now(),
        };
        setMessages(prev => [...prev, joinMsg]);
        setIsTyping(null);
      }, 1000);
    }
  };

  const renderMessageContent = (content: string) => {
    const parts = content.split(/(@\S+)/g);
    return parts.map((part, i) => {
      if (part.startsWith('@')) {
        return <span key={i} className="text-gold font-bold bg-gold/10 px-1 rounded mx-0.5">{part}</span>;
      }
      return part;
    });
  };

  if (step === 'home') {
    return (
      <div className="h-screen flex flex-col items-center justify-center p-8 text-center space-y-8 bg-[radial-gradient(circle_at_top,_var(--tw-gradient-stops))] from-gold/20 via-paper to-paper">
        <motion.div 
          initial={{ y: 20, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          className="space-y-4"
        >
          <div className="w-24 h-24 bg-gold rounded-3xl mx-auto flex items-center justify-center shadow-2xl shadow-gold/40">
            <Sparkles size={48} className="text-white" />
          </div>
          <h1 className="text-4xl font-bold font-serif tracking-tight">灵境古物</h1>
          <p className="text-ink/60 max-w-xs mx-auto">跨越千年的对话，让文物在指尖“活”起来</p>
        </motion.div>

        <motion.button
          whileHover={{ scale: 1.05 }}
          whileTap={{ scale: 0.95 }}
          onClick={handleIdentify}
          className="group relative flex flex-col items-center gap-4 p-8 bg-white rounded-[2.5rem] border border-gold/20 shadow-xl hover:shadow-2xl transition-all"
        >
          <div className="w-16 h-16 bg-ink text-paper rounded-full flex items-center justify-center group-hover:bg-gold transition-colors">
            <Camera size={32} />
          </div>
          <span className="font-bold text-lg">开启识别之旅</span>
          <div className="absolute -inset-1 bg-gold/10 rounded-[2.6rem] blur-xl -z-10 group-hover:bg-gold/20 transition-all" />
        </motion.button>
      </div>
    );
  }

  if (step === 'identifying') {
    return (
      <div className="h-screen flex flex-col items-center justify-center bg-ink text-paper p-8 space-y-8">
        <div className="relative w-64 h-64">
          <div className="absolute inset-0 border-2 border-gold/50 rounded-3xl animate-pulse" />
          <motion.div 
            animate={{ top: ['10%', '90%', '10%'] }}
            transition={{ duration: 2, repeat: Infinity, ease: "linear" }}
            className="absolute left-0 right-0 h-0.5 bg-gold shadow-[0_0_15px_rgba(197,160,89,0.8)] z-10"
          />
          <img 
            src="https://picsum.photos/seed/scan/400/400" 
            className="w-full h-full object-cover rounded-3xl opacity-40 grayscale"
            alt="Scanning"
          />
        </div>
        <div className="text-center space-y-2">
          <h2 className="text-xl font-bold tracking-widest animate-pulse">正在解析时空信号...</h2>
          <p className="text-paper/40 text-sm">正在连接大模型知识库</p>
        </div>
      </div>
    );
  }

  return (
    <div className="h-screen flex flex-col bg-paper relative overflow-hidden">
      {/* Header */}
      <header className="px-4 py-3 border-b border-ink/5 bg-white/80 backdrop-blur-md flex items-center justify-between sticky top-0 z-40">
        <div className="flex items-center gap-3">
          <button onClick={() => setStep('home')} className="p-2 hover:bg-ink/5 rounded-full transition-colors">
            <ChevronLeft size={20} />
          </button>
          <div className="flex -space-x-2">
            {activeRelics.map(relic => (
              <button 
                key={relic.id}
                onClick={() => setShowProfile(relic)}
                className="relative group"
              >
                <img 
                  src={relic.avatar} 
                  className="w-10 h-10 rounded-full border-2 border-white object-cover shadow-sm group-hover:scale-110 transition-transform" 
                  alt={relic.name}
                  referrerPolicy="no-referrer"
                />
                <div className="absolute -bottom-0.5 -right-0.5 w-3 h-3 bg-emerald-500 rounded-full border-2 border-white" />
              </button>
            ))}
          </div>
          <div className="ml-1">
            <h3 className="text-sm font-bold leading-none">
              {activeRelics.length > 1 ? `文物群聊 (${activeRelics.length})` : activeRelics[0]?.name}
            </h3>
            <p className="text-[10px] text-ink/40 font-medium mt-1">
              {activeRelics.length > 1 ? '正在进行关联探索' : '在线互动中'}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button className="p-2 text-ink/40 hover:bg-ink/5 rounded-full transition-colors">
            <MoreHorizontal size={22} />
          </button>
        </div>
      </header>

      {/* Chat Area */}
      <div 
        ref={scrollRef}
        className="flex-1 overflow-y-auto p-4 space-y-6 scroll-smooth"
      >
        {messages.map((msg) => (
          <div key={msg.id} className={cn(
            "flex flex-col",
            msg.senderId === 'user' ? "items-end" : "items-start"
          )}>
            {msg.type === 'system' ? (
              <div className="w-full flex justify-center my-2">
                <span className="px-3 py-1 bg-ink/5 rounded-full text-[10px] text-ink/40 font-bold uppercase tracking-wider">
                  {msg.content}
                </span>
              </div>
            ) : msg.type === 'creative_invite' ? (
              <div className="w-full max-w-[85%]">
                <CreativeProductInvite 
                  onConfirm={() => alert('开启文创生成...')}
                  onCancel={() => {}}
                />
              </div>
            ) : (
              <div className={cn(
                "flex gap-3 max-w-[85%]",
                msg.senderId === 'user' && "flex-row-reverse"
              )}>
                {msg.senderId !== 'user' && (
                  <button onClick={() => setShowProfile(activeRelics.find(r => r.id === msg.senderId) || null)}>
                    <img 
                      src={activeRelics.find(r => r.id === msg.senderId)?.avatar || MOCK_RELICS[msg.senderId]?.avatar} 
                      className="w-8 h-8 rounded-lg object-cover shadow-sm shrink-0" 
                      alt={msg.senderName}
                      referrerPolicy="no-referrer"
                    />
                  </button>
                )}
                <div className="space-y-1">
                  {msg.senderId !== 'user' && (
                    <span className="text-[10px] font-bold text-ink/40 ml-1">{msg.senderName}</span>
                  )}
                  <div className={cn(
                    "p-3 rounded-2xl text-sm shadow-sm",
                    msg.senderId === 'user' 
                      ? "bg-ink text-paper rounded-tr-none" 
                      : "bg-white text-ink border border-ink/5 rounded-tl-none"
                  )}>
                    {renderMessageContent(msg.content)}
                  </div>
                </div>
              </div>
            )}
          </div>
        ))}
        
        {pendingInvite && (
          <div className="w-full max-w-[85%]">
            <RelicInvite 
              relic={pendingInvite}
              onConfirm={() => handleAddRelic(pendingInvite)}
              onCancel={() => setPendingInvite(null)}
            />
          </div>
        )}

        {isTyping && (
          <div className="flex items-center gap-2 text-ink/30 italic text-xs ml-11">
            <span className="animate-bounce">.</span>
            <span className="animate-bounce delay-75">.</span>
            <span className="animate-bounce delay-150">.</span>
            {activeRelics.find(r => r.id === isTyping)?.name} 正在思考
          </div>
        )}
      </div>

      {/* Input Area */}
      <div className="p-4 bg-white/80 backdrop-blur-md border-t border-ink/5">
        <div className="flex items-center gap-2 bg-paper rounded-2xl p-2 border border-ink/5 shadow-inner">
          <button className="p-2 text-ink/40 hover:text-gold transition-colors">
            <Mic size={20} />
          </button>
          <input 
            type="text" 
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && handleSendMessage()}
            placeholder={activeRelics.length > 1 ? "在群聊中发言..." : "向文物提问..."}
            className="flex-1 bg-transparent border-none outline-none text-sm px-2 py-1"
          />
          <button className="p-2 text-ink/40 hover:text-gold transition-colors">
            <AtSign size={20} />
          </button>
          <button 
            onClick={handleSendMessage}
            disabled={!inputText.trim()}
            className={cn(
              "p-2 rounded-xl transition-all",
              inputText.trim() ? "bg-gold text-white shadow-lg shadow-gold/20" : "bg-ink/5 text-ink/20"
            )}
          >
            <Send size={20} />
          </button>
        </div>
      </div>

      {/* Overlays */}
      <AnimatePresence>
        {step === 'confirming' && selectedRelic && (
          <IdentificationConfirm 
            relic={selectedRelic} 
            onConfirm={handleConfirmRelic}
            onCancel={() => setStep('home')}
          />
        )}
        {step === 'theme_select' && (
          <ThemeSelection onSelect={handleThemeSelect} />
        )}
        {showProfile && (
          <RelicProfile 
            relic={showProfile} 
            onClose={() => setShowProfile(null)} 
          />
        )}
      </AnimatePresence>
    </div>
  );
}
