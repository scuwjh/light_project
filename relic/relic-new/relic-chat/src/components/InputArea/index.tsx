import { useState, useRef, useCallback, useEffect, type KeyboardEvent } from 'react';
import { Input, Button, Popover } from 'antd';
import { SendOutlined } from '@ant-design/icons';
import { useStreamMessage } from '@/hooks/useStreamMessage';
import { useMention } from '@/hooks/useMention';
import { MentionPopover } from './MentionPopover';
import styles from './index.module.css';

const { TextArea } = Input;

// 将纯文本转换为带 @高亮 的 HTML
function formatTextWithMentions(text: string): string {
  const parts = text.split(/(@\S+)/g);
  return parts
    .map((part) => {
      if (part.startsWith('@')) {
        return `<span class="${styles.mentionHighlight}">${part}</span>`;
      }
      return part.replace(/</g, '&lt;').replace(/>/g, '&gt;');
    })
    .join('');
}

interface Props {
  disabled?: boolean;
}

export function InputArea({ disabled = false }: Props) {
  const [value, setValue] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);

  const { sendMessage } = useStreamMessage();
  const {
    mentionOptions,
    showMention,
    handleInputChange,
    handleSelectMention,
    closeMention,
    selectedRelics,
    clearSelectedRelics,
  } = useMention();

  const handleSend = useCallback(() => {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;

    sendMessage(trimmed, selectedRelics.length > 0 ? selectedRelics : undefined);
    setValue('');
    clearSelectedRelics();
  }, [value, disabled, sendMessage, selectedRelics, clearSelectedRelics]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
    if (e.key === 'Escape' && showMention) {
      closeMention();
    }
  };

  const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const newValue = e.target.value;
    setValue(newValue);
    handleInputChange(newValue, e.target.selectionStart || 0);
  };

  // 同步 textarea 和 overlay 的滚动
  const handleScroll = useCallback(() => {
    if (textareaRef.current && overlayRef.current) {
      overlayRef.current.scrollTop = textareaRef.current.scrollTop;
    }
  }, []);

  const handleMentionSelect = (relic: { id: string; name: string; avatar: string }) => {
    const replacement = handleSelectMention(relic);
    const textarea = textareaRef.current;
    if (textarea) {
      const cursorPos = textarea.selectionStart || 0;
      const textBeforeCursor = value.slice(0, cursorPos);
      const atIndex = textBeforeCursor.lastIndexOf('@');
      const textAfterCursor = value.slice(cursorPos);
      const newValue = textBeforeCursor.slice(0, atIndex) + replacement + textAfterCursor;
      setValue(newValue);
    }
  };

  return (
    <div className={styles.container}>
      <div className={styles.inputWrapper}>
        <Popover
          open={showMention && mentionOptions.length > 0}
          content={
            <MentionPopover
              options={mentionOptions}
              onSelect={handleMentionSelect}
            />
          }
          placement="topLeft"
          trigger={[]}
        >
          <div className={styles.textareaWrapper}>
            <TextArea
              ref={textareaRef as any}
              value={value}
              onChange={handleChange}
              onKeyDown={handleKeyDown}
              onScroll={handleScroll}
              placeholder={disabled ? '消息已达上限' : '输入消息，@ 可提及文物...'}
              disabled={disabled}
              autoSize={{ minRows: 3, maxRows: 6 }}
              className={styles.textarea}
            />
            <div
              ref={overlayRef}
              className={styles.overlay}
              dangerouslySetInnerHTML={{ __html: formatTextWithMentions(value) + '\n' }}
            />
          </div>
        </Popover>

        <Button
          type="primary"
          icon={<SendOutlined />}
          onClick={handleSend}
          disabled={!value.trim() || disabled}
          className={styles.sendBtn}
        >
          发送
        </Button>
      </div>
    </div>
  );
}
