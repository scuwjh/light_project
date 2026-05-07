import { useState, useEffect, useRef } from 'react';
import styles from './TypewriterText.module.css';

interface Props {
  content: string;
  isStreaming: boolean;
  speed?: number; // 每个字符的显示间隔（毫秒）
}

export function TypewriterText({ content, isStreaming, speed = 30 }: Props) {
  const [displayedContent, setDisplayedContent] = useState('');
  const [currentIndex, setCurrentIndex] = useState(0);
  const prevContentRef = useRef('');

  useEffect(() => {
    // 如果内容变长了（流式追加），继续从当前位置显示
    if (content.length > prevContentRef.current.length) {
      // 内容追加了，继续打字
      prevContentRef.current = content;
    } else if (content !== prevContentRef.current) {
      // 内容完全变化，重置
      setDisplayedContent('');
      setCurrentIndex(0);
      prevContentRef.current = content;
    }
  }, [content]);

  useEffect(() => {
    if (currentIndex < content.length) {
      const timer = setTimeout(() => {
        setDisplayedContent(content.slice(0, currentIndex + 1));
        setCurrentIndex(currentIndex + 1);
      }, speed);
      return () => clearTimeout(timer);
    }
  }, [currentIndex, content, speed]);

  // 如果不是流式传输且内容已完全显示，直接显示全部内容
  if (!isStreaming && currentIndex >= content.length) {
    return <span className={styles.text}>{content}</span>;
  }

  return (
    <span className={styles.text}>
      {displayedContent}
      {(isStreaming || currentIndex < content.length) && (
        <span className={styles.cursor}>|</span>
      )}
    </span>
  );
}
