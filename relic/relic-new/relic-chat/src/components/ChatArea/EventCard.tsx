import { Tooltip } from 'antd';
import type { EventCardMessage } from '@/types';
import styles from './EventCard.module.css';

interface Props {
  message: EventCardMessage;
}

export function EventCard({ message }: Props) {
  if (message.eventType === 'status_typing') {
    return (
      <div className={styles.row}>
        <span className={styles.typingChip}>
          <span className={styles.dot} />
          {message.relicName} 正在思考
          <span className={styles.dots}>
            <span />
            <span />
            <span />
          </span>
        </span>
      </div>
    );
  }

  if (message.eventType === 'dispatch_decision') {
    // 如果 targetName 为 null，表示暂停发言
    if (!message.targetName) {
      return (
        <div className={styles.row}>
          <Tooltip title={message.reason || '调度器决定暂停发言'} placement="top">
            <span className={styles.pauseChip}>
              <span className={styles.pauseIcon}>⏸</span>
              暂停发言
            </span>
          </Tooltip>
        </div>
      );
    }

    const pct = message.confidence != null
      ? `${Math.round(message.confidence * 100)}%`
      : '';
    return (
      <div className={styles.row}>
        <Tooltip title={message.reason || '调度器决策'} placement="top">
          <span className={styles.dispatchChip}>
            <span className={styles.arrow}>→</span>
            {message.targetName}
            {pct && <span className={styles.confidence}>{pct}</span>}
          </span>
        </Tooltip>
      </div>
    );
  }

  return null;
}
