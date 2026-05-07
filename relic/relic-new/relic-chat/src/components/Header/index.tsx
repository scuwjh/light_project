import { HistoryOutlined } from '@ant-design/icons';
import styles from './index.module.css';

export function Header() {
  return (
    <header className={styles.header}>
      <div className={styles.brand}>
        <HistoryOutlined className={styles.icon} />
        <div className={styles.titleGroup}>
          <h1 className={styles.title}>RelicTalk · 文物灵动</h1>
          <p className={styles.subtitle}>AI-Native Heritage Interaction</p>
        </div>
      </div>
    </header>
  );
}
