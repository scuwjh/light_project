import { create } from 'zustand';
import type { Message } from '@/types';
import { getSessionMessages } from '@/services/api';

const MAX_MESSAGES_PER_CONVERSATION = 500;

interface MessageState {
  messages: Record<string, Message[]>;
  streamingMessageIds: string[]; // 支持多个流式消息
  loadedConversations: Set<string>; // 已加载过历史消息的会话
}

interface MessageActions {
  getMessages: (conversationId: string) => Message[];
  addMessage: (conversationId: string, message: Message) => void;
  updateStreamingContent: (messageId: string, content: string) => void;
  finishStreaming: (messageId: string) => void;
  stopStreaming: () => void;
  setStreaming: (messageId: string) => void;
  deleteConversationMessages: (conversationId: string) => void;
  isLimitReached: (conversationId: string) => boolean;
  fetchMessages: (conversationId: string) => Promise<void>;
}

export const useMessageStore = create<MessageState & MessageActions>()(
  (set, get) => ({
    // State
    messages: {},
    streamingMessageIds: [],
    loadedConversations: new Set(),

    // Actions
    getMessages: (conversationId) => get().messages[conversationId] || [],

    addMessage: (conversationId, message) => {
      console.log('[messageStore] addMessage:', { conversationId, message });
      set((state) => {
        const currentMessages = state.messages[conversationId] || [];
        return {
          messages: {
            ...state.messages,
            [conversationId]: [...currentMessages, message],
          },
        };
      });
    },

    updateStreamingContent: (messageId, content) => {
      console.log('[messageStore] updateStreamingContent:', { messageId, contentLength: content.length });
      set((state) => {
        const newMessages = { ...state.messages };
        for (const convId in newMessages) {
          newMessages[convId] = newMessages[convId].map((msg) =>
            msg.id === messageId ? { ...msg, content } : msg
          );
        }
        return { messages: newMessages };
      });
    },

    finishStreaming: (messageId) =>
      set((state) => {
        const newStreamingIds = state.streamingMessageIds.filter((id) => id !== messageId);

        const newMessages = { ...state.messages };
        for (const convId in newMessages) {
          newMessages[convId] = newMessages[convId].map((msg) =>
            msg.id === messageId
              ? { ...msg, isStreaming: false }
              : msg
          );
        }
        return {
          messages: newMessages,
          streamingMessageIds: newStreamingIds,
        };
      }),

    stopStreaming: () =>
      set((state) => {
        if (state.streamingMessageIds.length === 0) return state;

        const newMessages = { ...state.messages };
        state.streamingMessageIds.forEach((messageId) => {
          for (const convId in newMessages) {
            newMessages[convId] = newMessages[convId].map((msg) =>
              msg.id === messageId
                ? { ...msg, isStreaming: false }
                : msg
            );
          }
        });
        return {
          messages: newMessages,
          streamingMessageIds: [],
        };
      }),

    setStreaming: (messageId) =>
      set((state) => {
        // 避免重复添加
        if (state.streamingMessageIds.includes(messageId)) {
          return state;
        }
        return {
          streamingMessageIds: [...state.streamingMessageIds, messageId],
        };
      }),

    deleteConversationMessages: (conversationId) =>
      set((state) => {
        const { [conversationId]: _, ...rest } = state.messages;
        return { messages: rest };
      }),

    isLimitReached: (conversationId) => {
      const messages = get().messages[conversationId] || [];
      return messages.length >= MAX_MESSAGES_PER_CONVERSATION;
    },

    fetchMessages: async (conversationId) => {
      const { loadedConversations } = get();
      // 如果已经加载过，不再重复加载
      if (loadedConversations.has(conversationId)) {
        return;
      }

      try {
        const messages = await getSessionMessages(conversationId);
        set((state) => ({
          messages: {
            ...state.messages,
            [conversationId]: messages,
          },
          loadedConversations: new Set([...state.loadedConversations, conversationId]),
        }));
      } catch (error) {
        console.error('获取会话消息失败:', error);
      }
    },
  })
);
