import { useRef, useEffect } from 'react';
import { Empty } from 'antd';
import { useConversationStore } from '@/stores/conversationStore';
import { useMessageStore } from '@/stores/messageStore';
import { MessageBubble } from './MessageBubble';
import { SystemMessage } from './SystemMessage';
import { EventCard } from './EventCard';
import { InputArea } from '@/components/InputArea';
import { RecommendRelics } from '@/components/RecommendRelics';
import styles from './index.module.css';

export function ChatArea() {
  const listRef = useRef<HTMLDivElement>(null);
  const currentId = useConversationStore((s) => s.currentId);
  const conversations = useConversationStore((s) => s.conversations);

  // 直接订阅 messages 状态，而不是使用 getMessages 函数
  const allMessages = useMessageStore((s) => s.messages);
  const isLimitReachedFn = useMessageStore((s) => s.isLimitReached);
  const fetchMessages = useMessageStore((s) => s.fetchMessages);

  const currentConversation = conversations.find((c) => c.id === currentId);
  const messages = currentId ? (allMessages[currentId] || []) : [];
  const limitReached = currentId ? isLimitReachedFn(currentId) : false;

  // 切换会话时从后端获取消息历史
  useEffect(() => {
    if (currentId) {
      fetchMessages(currentId);
    }
  }, [currentId, fetchMessages]);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages]);

  if (!currentId || !currentConversation) {
    return (
      <div className={styles.empty}>
        <Empty description="你想先听哪件国宝的秘密？" />
        <RecommendRelics />
      </div>
    );
  }

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <h2 className={styles.title}>{currentConversation.title}</h2>
      </div>

      <div className={styles.messageList} ref={listRef}>
        {messages.map((msg) =>
          msg.senderType === 'system' ? (
            <SystemMessage key={msg.id} message={msg} />
          ) : msg.senderType === 'event' ? (
            <EventCard key={msg.id} message={msg} />
          ) : (
            <MessageBubble key={msg.id} message={msg} />
          )
        )}

        {limitReached && (
          <div className={styles.limitTip}>
            消息已达上限，请新建对话继续
          </div>
        )}
      </div>

      <InputArea disabled={limitReached} />
    </div>
  );
}
