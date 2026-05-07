import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { ConversationItem } from '@/types';

interface ConversationState {
  conversations: ConversationItem[];
  currentId: string | null;
  searchKeyword: string;
}

interface ConversationActions {
  setCurrentConversation: (id: string | null) => void;
  addConversation: (conv: ConversationItem) => void;
  deleteConversation: (id: string) => void;
  updateLastActive: (id: string) => void;
  addRelicToConversation: (conversationId: string, relicId: string) => void;
  setSearchKeyword: (keyword: string) => void;
  getFilteredConversations: () => ConversationItem[];
  setConversations: (conversations: ConversationItem[]) => void;
}

export const useConversationStore = create<ConversationState & ConversationActions>()(
  persist(
    (set, get) => ({
      // State
      conversations: [],
      currentId: null,
      searchKeyword: '',

      // Actions
      setCurrentConversation: (id) => set({ currentId: id }),

      addConversation: (conv) =>
        set((state) => ({
          conversations: [conv, ...state.conversations],
          currentId: conv.id,
        })),

      deleteConversation: (id) =>
        set((state) => ({
          conversations: state.conversations.filter((c) => c.id !== id),
          currentId: state.currentId === id ? null : state.currentId,
        })),

      updateLastActive: (id) =>
        set((state) => ({
          conversations: state.conversations
            .map((c) =>
              c.id === id ? { ...c, lastActiveTime: Date.now() } : c
            )
            .sort((a, b) => b.lastActiveTime - a.lastActiveTime),
        })),

      addRelicToConversation: (conversationId, relicId) =>
        set((state) => ({
          conversations: state.conversations.map((c) =>
            c.id === conversationId && !c.relicIds.includes(relicId)
              ? { ...c, relicIds: [...c.relicIds, relicId] }
              : c
          ),
        })),

      setSearchKeyword: (keyword) => set({ searchKeyword: keyword }),

      getFilteredConversations: () => {
        const { conversations, searchKeyword } = get();
        if (!searchKeyword.trim()) return conversations;
        return conversations.filter((c) =>
          c.title.toLowerCase().includes(searchKeyword.toLowerCase())
        );
      },

      setConversations: (conversations) => set({ conversations }),
    }),
    {
      name: 'relic-conversations',
    }
  )
);
