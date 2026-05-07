import type { SystemMessage as SystemMessageType } from '@/types';
import styles from './SystemMessage.module.css';

interface Props {
  message: SystemMessageType;
}

export function SystemMessage({ message }: Props) {
  return (
    <div className={styles.container}>
      <span className={styles.text}>{message.content}</span>
    </div>
  );
}
