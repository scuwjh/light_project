import { useState, useRef, useCallback, type KeyboardEvent } from 'react';
import { Input, Button, Popover } from 'antd';
import { SendOutlined, StopOutlined } from '@ant-design/icons';
import { useStreamMessage } from '@/hooks/useStreamMessage';
import { useMention } from '@/hooks/useMention';
import { MentionPopover } from './MentionPopover';
import styles from './index.module.css';

const { TextArea } = Input;

interface Props {
  disabled?: boolean;
}

export function InputArea({ disabled = false }: Props) {
  const [value, setValue] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const { sendMessage, stopStreaming, isStreaming } = useStreamMessage();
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
    if (!trimmed || isStreaming || disabled) return;

    sendMessage(trimmed, selectedRelics.length > 0 ? selectedRelics : undefined);
    setValue('');
    clearSelectedRelics();
  }, [value, isStreaming, disabled, sendMessage, selectedRelics, clearSelectedRelics]);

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
          <TextArea
            ref={textareaRef as any}
            value={value}
            onChange={handleChange}
            onKeyDown={handleKeyDown}
            placeholder={disabled ? '消息已达上限' : '输入消息，@ 可提及文物...'}
            disabled={disabled || isStreaming}
            autoSize={{ minRows: 3, maxRows: 6 }}
            className={styles.textarea}
          />
        </Popover>

        {isStreaming ? (
          <Button
            type="primary"
            danger
            icon={<StopOutlined />}
            onClick={stopStreaming}
            className={styles.stopBtn}
          >
            停止生成
          </Button>
        ) : (
          <Button
            type="primary"
            icon={<SendOutlined />}
            onClick={handleSend}
            disabled={!value.trim() || disabled}
            className={styles.sendBtn}
          >
            发送
          </Button>
        )}
      </div>
    </div>
  );
}
