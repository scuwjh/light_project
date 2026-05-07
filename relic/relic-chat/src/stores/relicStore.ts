import { create } from 'zustand';
import type { RelicDetail, RelicBrief } from '@/types';
import { getRelicList } from '@/services/api';

interface RelicState {
  relics: Record<string, RelicDetail>;
  recommendedRelics: RelicBrief[];
  identifiedRelics: RelicBrief[]; // 已识别文物（从后端获取）
  recognizedRelicIds: string[]; // 本地已选中的文物ID列表（用于多选）
}

interface RelicActions {
  addRelic: (relic: RelicDetail) => void;
  getRelic: (id: string) => RelicDetail | undefined;
  setRecommendedRelics: (relics: RelicBrief[]) => void;
  setIdentifiedRelics: (relics: RelicBrief[]) => void;
  fetchIdentifiedRelics: () => Promise<void>;
  getConversationRelics: (relicIds: string[]) => RelicBrief[];
  addRecognizedRelic: (relicId: string) => void;
  removeRecognizedRelic: (relicId: string) => void;
  getRecognizedRelics: () => RelicBrief[];
}

export const useRelicStore = create<RelicState & RelicActions>()(
  (set, get) => ({
    // State
    relics: {},
    recommendedRelics: [],
    identifiedRelics: [],
    recognizedRelicIds: [],

    // Actions
    addRelic: (relic) =>
      set((state) => ({
        relics: { ...state.relics, [relic.id]: relic },
      })),

    getRelic: (id) => get().relics[id],

    setRecommendedRelics: (relics) => set({ recommendedRelics: relics }),

    setIdentifiedRelics: (relics) => set({ identifiedRelics: relics }),

    fetchIdentifiedRelics: async () => {
      try {
        const response = await getRelicList();
        // 使用后端返回的 identified_relics
        const identifiedRelics = response.identified_relics.map((r) => ({
          id: r.id,
          name: r.name,
          avatar: r.avatar || '',
        }));
        set({ identifiedRelics });

        // 同时更新本地 relics 缓存
        const relicsMap = { ...get().relics };
        response.all_relics.forEach((r) => {
          if (!relicsMap[r.id]) {
            relicsMap[r.id] = {
              id: r.id,
              name: r.name,
              avatar: r.avatar || '',
              dynasty: '',
              origin: '',
              museum: '',
              description: '',
              images: [],
            };
          }
        });
        set({ relics: relicsMap });
      } catch (error) {
        console.error('Failed to fetch identified relics:', error);
      }
    },

    getConversationRelics: (relicIds) => {
      const { relics } = get();
      return relicIds
        .map((id) => relics[id])
        .filter(Boolean)
        .map(({ id, name, avatar }) => ({ id, name, avatar }));
    },

    // 本地多选操作（不影响后端）
    addRecognizedRelic: (relicId) =>
      set((state) => ({
        recognizedRelicIds: state.recognizedRelicIds.includes(relicId)
          ? state.recognizedRelicIds
          : [...state.recognizedRelicIds, relicId],
      })),

    removeRecognizedRelic: (relicId) =>
      set((state) => ({
        recognizedRelicIds: state.recognizedRelicIds.filter((id) => id !== relicId),
      })),

    getRecognizedRelics: () => {
      const { identifiedRelics, recognizedRelicIds } = get();
      // 如果有选中的文物ID，返回选中的；否则返回所有已识别文物
      if (recognizedRelicIds.length > 0) {
        return identifiedRelics.filter((r) => recognizedRelicIds.includes(r.id));
      }
      return identifiedRelics;
    },
  })
);
