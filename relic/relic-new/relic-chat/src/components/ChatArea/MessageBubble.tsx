import type { UserMessage, RelicMessage } from '@/types';
import { useRelicStore } from '@/stores/relicStore';
import styles from './MessageBubble.module.css';

const DEFAULT_USER_AVATAR = '/default-user-avatar.svg';
const DEFAULT_RELIC_AVATAR = '/default-relic-avatar.svg';

// 渲染带 @文物 高亮的文本
function renderTextWithMention(content: string, isUser: boolean) {
  const parts = content.split(/(@\S+)/g);

  return (
    <p className={styles.text}>
      {parts.map((part, index) => {
        if (part.startsWith('@')) {
          return (
            <span key={index} className={styles.mention}>
              {part}
            </span>
          );
        }
        return part;
      })}
    </p>
  );
}

interface Props {
  message: UserMessage | RelicMessage;
}

export function MessageBubble({ message }: Props) {
  const isUser = message.senderType === 'user';
  const getRelic = useRelicStore((s) => s.getRelic);

  // 获取文物头像：优先使用消息中的头像，否则从 relicStore 获取
  const getRelicAvatar = () => {
    if (message.senderType !== 'relic') return '';
    if (message.senderAvatar) return message.senderAvatar;
    const relic = getRelic(message.senderId);
    return relic?.avatar || DEFAULT_RELIC_AVATAR;
  };

  const handleAvatarClick = () => {
    if (message.senderType === 'relic') {
      window.dispatchEvent(
        new CustomEvent('show-relic-detail', {
          detail: { relicId: message.senderId },
        })
      );
    }
  };

  const renderContent = () => {
    switch (message.type) {
      case 'text':
        return renderTextWithMention(message.content, isUser);
      case 'image':
        return (
          <img src={message.content} alt="图片" className={styles.image} />
        );
      case 'video':
        return (
          <video src={message.content} controls className={styles.video} />
        );
      case 'audio':
        return <audio src={message.content} controls className={styles.audio} />;
      default:
        return <p className={styles.text}>{message.content}</p>;
    }
  };

  return (
    <div
      className={`${styles.container} ${isUser ? styles.user : styles.relic}`}
    >
      {!isUser && message.senderType === 'relic' && (
        <img
          src={getRelicAvatar()}
          alt={message.senderName}
          className={styles.avatar}
          onClick={handleAvatarClick}
        />
      )}

      {isUser && (
        <img
          src={DEFAULT_USER_AVATAR}
          alt="用户"
          className={styles.avatar}
        />
      )}

      <div className={styles.bubble}>
        {!isUser && message.senderType === 'relic' && (
          <span className={styles.name}>{message.senderName}</span>
        )}
        {renderContent()}
      </div>
    </div>
  );
}
