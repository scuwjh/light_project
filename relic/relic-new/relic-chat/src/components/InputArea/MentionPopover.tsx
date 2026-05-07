import { TeamOutlined, PlusOutlined } from '@ant-design/icons';
import type { MentionOption } from '@/types';
import styles from './MentionPopover.module.css';

interface Props {
  options: MentionOption[];
  onSelect: (option: MentionOption) => void;
}

export function MentionPopover({ options, onSelect }: Props) {
  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <TeamOutlined className={styles.headerIcon} />
        <span className={styles.headerText}>提及文物加入对话</span>
      </div>
      <div className={styles.list}>
        {options.map((option) => (
          <div
            key={option.id}
            className={styles.item}
            onClick={() => onSelect(option)}
          >
            <img src={option.avatar} alt={option.name} className={styles.avatar} />
            <div className={styles.info}>
              <span className={styles.name}>{option.name}</span>
              {option.description && (
                <p className={styles.description}>"{option.description}"</p>
              )}
            </div>
            <PlusOutlined className={styles.plusIcon} />
          </div>
        ))}
      </div>
    </div>
  );
}
