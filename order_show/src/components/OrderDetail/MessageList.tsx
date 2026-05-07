import React from 'react';
import { Message, OrderAttr } from '../../types';
import { tsMsToStr } from '../../utils';

interface MessageListProps {
  title: string;
  messages: Message[];
  externalMessages?: { text: string; ts_ms: number }[];
  text2note?: Record<string, string>;
  message2index?: Record<string, number>;
  bgColor?: string;
  titleColor?: string;
}

const MessageList: React.FC<MessageListProps> = ({
  title,
  messages,
  externalMessages = [],
  text2note = {},
  message2index = {},
  bgColor = 'bg-white',
  titleColor = 'bg-primary',
}) => {
  // 合并内部消息和外部消息
  const allEvents = [
    ...messages.map((msg) => ({
      type: 'message' as const,
      data: msg,
      ts_ms: msg.ts_ms,
    })),
    ...externalMessages.map((msg) => ({
      type: 'external' as const,
      data: msg,
      ts_ms: msg.ts_ms,
    })),
  ].sort((a, b) => a.ts_ms - b.ts_ms);

  // 按消息创建句子标签映射
  const sentence2label = text2note || {};

  return (
    <div className="space-y-4">
      <div className={`${titleColor} text-white px-4 py-3 rounded-lg font-semibold uppercase tracking-wide dark:shadow-lg dark:shadow-black/20`}>
        {title}
      </div>

      {allEvents.length === 0 ? (
        <div className="bg-muted rounded-lg p-4 text-center text-gray-500 dark:text-slate-400 dark:bg-slate-900">
          暂无消息
        </div>
      ) : (
        <div className="space-y-4">
          {allEvents.map((event, index) => {
            if (event.type === 'external') {
              const externalMsg = event.data as { text: string; ts_ms: number };
              return (
                <div key={`external-${index}`} className="flex justify-center">
                  <div className="px-4 py-2 bg-amber-50 text-amber-800 rounded-full text-xs font-semibold border border-amber-200 shadow-sm dark:bg-amber-900/40 dark:text-amber-100 dark:border-amber-500/40">
                    <span className="text-amber-600 mr-2 dark:text-amber-200">{tsMsToStr(externalMsg.ts_ms)}</span>
                    {externalMsg.text}
                  </div>
                </div>
              );
            }

            const msg = event.data as Message;
            const note = sentence2label[msg.text] || '';
            const msgIndex = message2index[msg.text];
            const isUser = msg.from_user;
            const isAdvisor = !isUser;

              return (
                <div key={index} className={`flex ${isAdvisor ? 'justify-end' : 'justify-start'}`}>
                  <div
                    className={`
                    max-w-[85%] p-4 rounded-2xl relative group transition-all duration-300 hover:scale-[1.01]
                    ${isAdvisor
                      ? 'bg-blue-500 text-white rounded-tr-sm shadow-lg shadow-blue-500/20 dark:shadow-blue-900/30'
                      : 'bg-white text-gray-800 rounded-tl-sm shadow-sm border border-gray-100 dark:bg-slate-900 dark:text-slate-100 dark:border-slate-800'}
                  `}
                  >
                    <div className={`flex justify-between items-center mb-2 text-[11px] font-bold uppercase tracking-wider ${isAdvisor ? 'text-blue-100 dark:text-blue-200' : 'text-gray-400 dark:text-slate-400'}`}>
                      <span>{isUser ? '用户' : msg.role || '顾问'}</span>
                      <span className="flex items-center gap-2">
                        {tsMsToStr(msg.ts_ms)}
                        {msgIndex !== undefined && (
                          <span className="text-xs opacity-70">#{msgIndex}</span>
                      )}
                    </span>
                  </div>

                  <div className="text-sm leading-relaxed font-medium whitespace-pre-wrap break-words">
                    {msg.text}
                  </div>

                  {note && (
                    <div
                      className={`mt-3 inline-flex items-center gap-2 text-xs px-3 py-1 rounded-full ${
                        isAdvisor ? 'bg-blue-600/50 text-blue-50' : 'bg-gray-100 text-gray-600 dark:bg-slate-800 dark:text-slate-200'
                      }`}
                    >
                      <span>{note}</span>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default MessageList;
