import { useState, useCallback, useMemo, useEffect } from 'react';
import { useConversationStore } from '@/stores/conversationStore';
import { getMentionOptions } from '@/services/api';
import type { MentionOption } from '@/types';

interface UseMentionReturn {
  mentionOptions: MentionOption[];
  showMention: boolean;
  mentionFilter: string;
  selectedRelics: string[];
  handleInputChange: (value: string, cursorPosition: number) => void;
  handleSelectMention: (relic: MentionOption) => string;
  closeMention: () => void;
  clearSelectedRelics: () => void;
}

export function useMention(): UseMentionReturn {
  const [showMention, setShowMention] = useState(false);
  const [mentionFilter, setMentionFilter] = useState('');
  const [selectedRelics, setSelectedRelics] = useState<string[]>([]);
  const [allOptions, setAllOptions] = useState<MentionOption[]>([]);

  const currentId = useConversationStore((s) => s.currentId);

  // 从后端获取 @ 候选列表
  useEffect(() => {
    if (!currentId) {
      setAllOptions([]);
      return;
    }

    getMentionOptions(currentId)
      .then((response) => {
        // 转换后端格式为前端格式
        const relicOptions: MentionOption[] = response.relics.map((r) => ({
          id: r.relic_id,
          name: r.name,
          avatar: r.avatar || '',
          type: 'relic' as const,
          description: r.description,
        }));
        const toolOptions: MentionOption[] = response.tools.map((t) => ({
          id: t.tool_id,
          name: t.name,
          avatar: '',
          type: 'tool' as const,
          command: t.command,
          description: t.description,
        }));
        setAllOptions([...relicOptions, ...toolOptions]);
      })
      .catch((err) => {
        console.error('获取 @ 候选列表失败:', err);
        setAllOptions([]);
      });
  }, [currentId]);

  const mentionOptions = useMemo(() => {
    if (!mentionFilter) return allOptions;
    return allOptions.filter((r) =>
      r.name.toLowerCase().includes(mentionFilter.toLowerCase())
    );
  }, [allOptions, mentionFilter]);

  const handleInputChange = useCallback(
    (value: string, cursorPosition: number) => {
      const textBeforeCursor = value.slice(0, cursorPosition);
      const atIndex = textBeforeCursor.lastIndexOf('@');

      if (atIndex !== -1) {
        const textAfterAt = textBeforeCursor.slice(atIndex + 1);
        if (!textAfterAt.includes(' ')) {
          setShowMention(true);
          setMentionFilter(textAfterAt);
          return;
        }
      }

      setShowMention(false);
      setMentionFilter('');
    },
    []
  );

  const handleSelectMention = useCallback(
    (relic: MentionOption): string => {
      setSelectedRelics((prev) =>
        prev.includes(relic.id) ? prev : [...prev, relic.id]
      );
      setShowMention(false);
      setMentionFilter('');
      return `@${relic.name} `;
    },
    []
  );

  const closeMention = useCallback(() => {
    setShowMention(false);
    setMentionFilter('');
  }, []);

  const clearSelectedRelics = useCallback(() => {
    setSelectedRelics([]);
  }, []);

  return {
    mentionOptions,
    showMention,
    mentionFilter,
    selectedRelics,
    handleInputChange,
    handleSelectMention,
    closeMention,
    clearSelectedRelics,
  };
}
