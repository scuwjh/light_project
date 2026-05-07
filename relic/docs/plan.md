# 文物群聊对话系统 - 技术实现方案

## 1. 项目初始化

### 1.1 创建项目
```bash
npm create vite@latest relic-chat -- --template react-ts
cd relic-chat
```

### 1.2 安装依赖
```bash
# 核心依赖
npm install zustand antd axios

# 开发依赖
npm install -D @types/node tailwindcss postcss autoprefixer
```

### 1.3 目录结构
```
src/
├── components/          # UI 组件
│   ├── ConversationList/
│   ├── ChatArea/
│   ├── InputArea/
│   ├── RelicDetailModal/
│   ├── InviteRelicModal/
│   └── RecommendRelics/
├── stores/              # Zustand 状态管理
├── services/            # API 服务层
├── hooks/               # 自定义 Hooks
├── types/               # TypeScript 类型定义
├── utils/               # 工具函数
├── styles/              # 全局样式
├── App.tsx
└── main.tsx
```

---

## 2. 类型定义实现

### 2.1 src/types/index.ts
```typescript
// ==================== 基础类型 ====================

export type MessageType = 'text' | 'image' | 'audio' | 'video' | 'system';
export type SenderType = 'user' | 'relic';
export type SystemMessageType = 'join' | 'leave' | 'limit_reached';

// ==================== 文物相关 ====================

export interface RelicDetail {
  id: string;
  name: string;
  avatar: string;
  dynasty: string;
  origin: string;
  museum: string;
  description: string;
  images: string[];
}

export interface RelicBrief {
  id: string;
  name: string;
  avatar: string;
}

// ==================== 对话相关 ====================

export interface ConversationItem {
  id: string;
  title: string;
  summary: string;
  coverImage: string;
  lastActiveTime: number;
  relicIds: string[];  // 参与对话的文物 ID
}

// ==================== 消息相关 ====================

export interface BaseMessage {
  id: string;
  conversationId: string;
  timestamp: number;
}

export interface UserMessage extends BaseMessage {
  senderType: 'user';
  type: Exclude<MessageType, 'system'>;
  content: string;
  mentionedRelics?: string[];
}

export interface RelicMessage extends BaseMessage {
  senderType: 'relic';
  senderId: string;
  senderName: string;
  senderAvatar: string;
  type: Exclude<MessageType, 'system'>;
  content: string;
  isStreaming?: boolean;
}

export interface SystemMessage extends BaseMessage {
  senderType: 'system';
  type: 'system';
  systemType: SystemMessageType;
  content: string;
  relicId?: string;
  relicName?: string;
}

export type Message = UserMessage | RelicMessage | SystemMessage;

// ==================== API 相关 ====================

export interface RecognizeResponse {
  relicId: string;
  relicName: string;
  relicAvatar: string;
  title: string;
  summary: string;
  greeting: string;
}

export interface SendMessageRequest {
  conversationId: string;
  content: string;
  type: MessageType;
  mentionedRelics?: string[];
}

export interface StreamChunk {
  type: 'content' | 'invite' | 'done' | 'switch';
  senderId?: string;
  senderName?: string;
  senderAvatar?: string;
  content?: string;
  inviteRelic?: {
    relicId: string;
    relicName: string;
    relicAvatar: string;
    reason: string;
  };
}

// ==================== 组件 Props ====================

export interface MentionOption {
  id: string;
  name: string;
  avatar: string;
}
```

---

## 3. 状态管理实现

### 3.1 src/stores/conversationStore.ts
```typescript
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
    }),
    {
      name: 'relic-conversations',
    }
  )
);
```

### 3.2 src/stores/messageStore.ts
```typescript
import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { Message } from '@/types';

const MAX_MESSAGES_PER_CONVERSATION = 500;

interface MessageState {
  messages: Record<string, Message[]>;
  streamingMessageId: string | null;
  isStreaming: boolean;
}

interface MessageActions {
  getMessages: (conversationId: string) => Message[];
  addMessage: (conversationId: string, message: Message) => void;
  updateStreamingContent: (messageId: string, content: string) => void;
  finishStreaming: (messageId: string) => void;
  stopStreaming: () => void;
  setStreaming: (messageId: string | null) => void;
  deleteConversationMessages: (conversationId: string) => void;
  isLimitReached: (conversationId: string) => boolean;
}

export const useMessageStore = create<MessageState & MessageActions>()(
  persist(
    (set, get) => ({
      // State
      messages: {},
      streamingMessageId: null,
      isStreaming: false,

      // Actions
      getMessages: (conversationId) => get().messages[conversationId] || [],

      addMessage: (conversationId, message) =>
        set((state) => {
          const currentMessages = state.messages[conversationId] || [];
          return {
            messages: {
              ...state.messages,
              [conversationId]: [...currentMessages, message],
            },
          };
        }),

      updateStreamingContent: (messageId, content) =>
        set((state) => {
          const newMessages = { ...state.messages };
          for (const convId in newMessages) {
            newMessages[convId] = newMessages[convId].map((msg) =>
              msg.id === messageId ? { ...msg, content } : msg
            );
          }
          return { messages: newMessages };
        }),

      finishStreaming: (messageId) =>
        set((state) => {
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
            streamingMessageId: null,
            isStreaming: false,
          };
        }),

      stopStreaming: () =>
        set((state) => {
          if (!state.streamingMessageId) return state;
          const newMessages = { ...state.messages };
          for (const convId in newMessages) {
            newMessages[convId] = newMessages[convId].map((msg) =>
              msg.id === state.streamingMessageId
                ? { ...msg, isStreaming: false }
                : msg
            );
          }
          return {
            messages: newMessages,
            streamingMessageId: null,
            isStreaming: false,
          };
        }),

      setStreaming: (messageId) =>
        set({
          streamingMessageId: messageId,
          isStreaming: messageId !== null,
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
    }),
    {
      name: 'relic-messages',
    }
  )
);
```

### 3.3 src/stores/relicStore.ts
```typescript
import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { RelicDetail, RelicBrief } from '@/types';

interface RelicState {
  relics: Record<string, RelicDetail>;
  recommendedRelics: RelicBrief[];
}

interface RelicActions {
  addRelic: (relic: RelicDetail) => void;
  getRelic: (id: string) => RelicDetail | undefined;
  setRecommendedRelics: (relics: RelicBrief[]) => void;
  getConversationRelics: (relicIds: string[]) => RelicBrief[];
}

export const useRelicStore = create<RelicState & RelicActions>()(
  persist(
    (set, get) => ({
      // State
      relics: {},
      recommendedRelics: [],

      // Actions
      addRelic: (relic) =>
        set((state) => ({
          relics: { ...state.relics, [relic.id]: relic },
        })),

      getRelic: (id) => get().relics[id],

      setRecommendedRelics: (relics) => set({ recommendedRelics: relics }),

      getConversationRelics: (relicIds) => {
        const { relics } = get();
        return relicIds
          .map((id) => relics[id])
          .filter(Boolean)
          .map(({ id, name, avatar }) => ({ id, name, avatar }));
      },
    }),
    {
      name: 'relic-cache',
    }
  )
);
```

---

## 4. API 服务层实现

### 4.1 src/services/api.ts
```typescript
import axios from 'axios';
import { message } from 'antd';
import type {
  RecognizeResponse,
  RelicDetail,
  RelicBrief,
  SendMessageRequest,
} from '@/types';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 30000,
});

// 请求拦截器
api.interceptors.request.use(
  (config) => config,
  (error) => Promise.reject(error)
);

// 响应拦截器
api.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const msg = error.response?.data?.message || '网络请求失败';
    message.error(msg);
    return Promise.reject(error);
  }
);

// ==================== 文物相关 ====================

export async function recognizeRelic(file: File): Promise<RecognizeResponse> {
  const formData = new FormData();
  formData.append('image', file);
  return api.post('/relic/recognize', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
}

export async function getRelicDetail(id: string): Promise<RelicDetail> {
  return api.get(`/relic/detail/${id}`);
}

export async function getRecommendedRelics(): Promise<RelicBrief[]> {
  return api.get('/relic/recommend');
}

// ==================== 聊天相关 ====================

export async function stopGeneration(conversationId: string): Promise<void> {
  return api.post('/chat/stop', { conversationId });
}

// 流式消息发送（见 stream.ts）
```

### 4.2 src/services/stream.ts
```typescript
import type { SendMessageRequest, StreamChunk } from '@/types';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

export interface StreamCallbacks {
  onContent: (chunk: StreamChunk) => void;
  onInvite: (chunk: StreamChunk) => void;
  onSwitch: (chunk: StreamChunk) => void;
  onDone: () => void;
  onError: (error: Error) => void;
}

export class StreamController {
  private abortController: AbortController | null = null;

  async sendMessage(
    request: SendMessageRequest,
    callbacks: StreamCallbacks
  ): Promise<void> {
    this.abortController = new AbortController();

    try {
      const response = await fetch(`${API_BASE_URL}/chat/send`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(request),
        signal: this.abortController.signal,
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const reader = response.body?.getReader();
      if (!reader) {
        throw new Error('No response body');
      }

      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6);
            if (data === '[DONE]') {
              callbacks.onDone();
              return;
            }

            try {
              const chunk: StreamChunk = JSON.parse(data);
              switch (chunk.type) {
                case 'content':
                  callbacks.onContent(chunk);
                  break;
                case 'invite':
                  callbacks.onInvite(chunk);
                  break;
                case 'switch':
                  callbacks.onSwitch(chunk);
                  break;
                case 'done':
                  callbacks.onDone();
                  return;
              }
            } catch (e) {
              console.error('Failed to parse chunk:', e);
            }
          }
        }
      }
    } catch (error) {
      if ((error as Error).name === 'AbortError') {
        // 用户主动取消，不触发错误回调
        return;
      }
      callbacks.onError(error as Error);
    }
  }

  abort(): void {
    this.abortController?.abort();
    this.abortController = null;
  }
}

// 单例
export const streamController = new StreamController();
```

---

## 5. 自定义 Hooks 实现

### 5.1 src/hooks/useStreamMessage.ts
```typescript
import { useCallback, useRef } from 'react';
import { message } from 'antd';
import { useMessageStore } from '@/stores/messageStore';
import { useConversationStore } from '@/stores/conversationStore';
import { useRelicStore } from '@/stores/relicStore';
import { streamController, type StreamCallbacks } from '@/services/stream';
import type { Message, RelicMessage, StreamChunk } from '@/types';

interface UseStreamMessageReturn {
  sendMessage: (content: string, mentionedRelics?: string[]) => Promise<void>;
  stopStreaming: () => void;
  isStreaming: boolean;
}

export function useStreamMessage(): UseStreamMessageReturn {
  const currentId = useConversationStore((s) => s.currentId);
  const updateLastActive = useConversationStore((s) => s.updateLastActive);
  const { addMessage, updateStreamingContent, finishStreaming, setStreaming, isStreaming } =
    useMessageStore();
  const addRelic = useRelicStore((s) => s.addRelic);

  const currentMessageIdRef = useRef<string | null>(null);
  const contentBufferRef = useRef<string>('');
  const pendingInviteRef = useRef<StreamChunk['inviteRelic'] | null>(null);

  const createRelicMessage = useCallback(
    (chunk: StreamChunk): RelicMessage => ({
      id: `msg_${Date.now()}_${Math.random().toString(36).slice(2)}`,
      conversationId: currentId!,
      senderType: 'relic',
      senderId: chunk.senderId!,
      senderName: chunk.senderName!,
      senderAvatar: chunk.senderAvatar!,
      type: 'text',
      content: '',
      timestamp: Date.now(),
      isStreaming: true,
    }),
    [currentId]
  );

  const sendMessage = useCallback(
    async (content: string, mentionedRelics?: string[]) => {
      if (!currentId || isStreaming) return;

      // 添加用户消息
      const userMessage: Message = {
        id: `msg_${Date.now()}`,
        conversationId: currentId,
        senderType: 'user',
        type: 'text',
        content,
        mentionedRelics,
        timestamp: Date.now(),
      };
      addMessage(currentId, userMessage);
      updateLastActive(currentId);

      contentBufferRef.current = '';
      currentMessageIdRef.current = null;

      const callbacks: StreamCallbacks = {
        onContent: (chunk) => {
          if (!currentMessageIdRef.current) {
            // 新的文物开始说话
            const relicMessage = createRelicMessage(chunk);
            currentMessageIdRef.current = relicMessage.id;
            contentBufferRef.current = chunk.content || '';
            addMessage(currentId, relicMessage);
            setStreaming(relicMessage.id);
          } else {
            // 继续追加内容
            contentBufferRef.current += chunk.content || '';
            updateStreamingContent(
              currentMessageIdRef.current,
              contentBufferRef.current
            );
          }
        },

        onSwitch: (chunk) => {
          // 当前文物说完，切换到下一个
          if (currentMessageIdRef.current) {
            finishStreaming(currentMessageIdRef.current);
          }
          const relicMessage = createRelicMessage(chunk);
          currentMessageIdRef.current = relicMessage.id;
          contentBufferRef.current = '';
          addMessage(currentId, relicMessage);
          setStreaming(relicMessage.id);
        },

        onInvite: (chunk) => {
          pendingInviteRef.current = chunk.inviteRelic || null;
          // 触发邀请弹窗（通过事件或状态）
          window.dispatchEvent(
            new CustomEvent('relic-invite', { detail: chunk.inviteRelic })
          );
        },

        onDone: () => {
          if (currentMessageIdRef.current) {
            finishStreaming(currentMessageIdRef.current);
          }
          currentMessageIdRef.current = null;
        },

        onError: (error) => {
          message.error('消息发送失败，请重试');
          console.error('Stream error:', error);
          if (currentMessageIdRef.current) {
            finishStreaming(currentMessageIdRef.current);
          }
        },
      };

      await streamController.sendMessage(
        {
          conversationId: currentId,
          content,
          type: 'text',
          mentionedRelics,
        },
        callbacks
      );
    },
    [
      currentId,
      isStreaming,
      addMessage,
      updateLastActive,
      createRelicMessage,
      setStreaming,
      updateStreamingContent,
      finishStreaming,
    ]
  );

  const stopStreaming = useCallback(() => {
    streamController.abort();
    if (currentMessageIdRef.current) {
      finishStreaming(currentMessageIdRef.current);
    }
  }, [finishStreaming]);

  return {
    sendMessage,
    stopStreaming,
    isStreaming,
  };
}
```

### 5.2 src/hooks/useMention.ts
```typescript
import { useState, useCallback, useMemo } from 'react';
import { useConversationStore } from '@/stores/conversationStore';
import { useRelicStore } from '@/stores/relicStore';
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

  const currentId = useConversationStore((s) => s.currentId);
  const conversations = useConversationStore((s) => s.conversations);
  const getConversationRelics = useRelicStore((s) => s.getConversationRelics);

  const currentConversation = useMemo(
    () => conversations.find((c) => c.id === currentId),
    [conversations, currentId]
  );

  const mentionOptions = useMemo(() => {
    if (!currentConversation) return [];
    const relics = getConversationRelics(currentConversation.relicIds);
    if (!mentionFilter) return relics;
    return relics.filter((r) =>
      r.name.toLowerCase().includes(mentionFilter.toLowerCase())
    );
  }, [currentConversation, getConversationRelics, mentionFilter]);

  const handleInputChange = useCallback(
    (value: string, cursorPosition: number) => {
      // 检查光标前是否有 @
      const textBeforeCursor = value.slice(0, cursorPosition);
      const atIndex = textBeforeCursor.lastIndexOf('@');

      if (atIndex !== -1) {
        const textAfterAt = textBeforeCursor.slice(atIndex + 1);
        // 如果 @ 后面没有空格，显示提及列表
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
```

---

## 6. 核心组件实现

### 6.1 主布局 src/App.tsx
```typescript
import { useEffect } from 'react';
import { ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import { ConversationList } from '@/components/ConversationList';
import { ChatArea } from '@/components/ChatArea';
import { RelicDetailModal } from '@/components/RelicDetailModal';
import { InviteRelicModal } from '@/components/InviteRelicModal';
import { useRelicStore } from '@/stores/relicStore';
import { getRecommendedRelics } from '@/services/api';
import styles from './App.module.css';

function App() {
  const setRecommendedRelics = useRelicStore((s) => s.setRecommendedRelics);

  useEffect(() => {
    // 加载推荐文物
    getRecommendedRelics().then(setRecommendedRelics).catch(console.error);
  }, [setRecommendedRelics]);

  return (
    <ConfigProvider locale={zhCN}>
      <div className={styles.container}>
        <aside className={styles.sidebar}>
          <ConversationList />
        </aside>
        <main className={styles.main}>
          <ChatArea />
        </main>
      </div>
      <RelicDetailModal />
      <InviteRelicModal />
    </ConfigProvider>
  );
}

export default App;
```

### 6.2 src/App.module.css
```css
.container {
  display: flex;
  height: 100vh;
  width: 100vw;
  overflow: hidden;
}

.sidebar {
  width: 16.666%;  /* 1/6 */
  min-width: 280px;
  max-width: 360px;
  border-right: 1px solid #e8e8e8;
  background: #fafafa;
}

.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: #fff;
}
```

### 6.3 对话列表组件 src/components/ConversationList/index.tsx
```typescript
import { useState } from 'react';
import { Input, Button, Empty, Modal, Upload, message } from 'antd';
import { PlusOutlined, SearchOutlined, DeleteOutlined } from '@ant-design/icons';
import { useConversationStore } from '@/stores/conversationStore';
import { useMessageStore } from '@/stores/messageStore';
import { useRelicStore } from '@/stores/relicStore';
import { recognizeRelic } from '@/services/api';
import { RecommendRelics } from '@/components/RecommendRelics';
import type { UploadFile } from 'antd/es/upload/interface';
import styles from './index.module.css';

export function ConversationList() {
  const [uploadModalVisible, setUploadModalVisible] = useState(false);
  const [uploading, setUploading] = useState(false);

  const {
    conversations,
    currentId,
    searchKeyword,
    setCurrentConversation,
    addConversation,
    deleteConversation,
    setSearchKeyword,
    getFilteredConversations,
  } = useConversationStore();

  const { addMessage, deleteConversationMessages } = useMessageStore();
  const { addRelic } = useRelicStore();

  const filteredConversations = getFilteredConversations();

  const handleUpload = async (file: File) => {
    setUploading(true);
    try {
      const result = await recognizeRelic(file);

      // 创建新对话
      const newConversation = {
        id: `conv_${Date.now()}`,
        title: result.title,
        summary: result.summary,
        coverImage: result.relicAvatar,
        lastActiveTime: Date.now(),
        relicIds: [result.relicId],
      };

      // 缓存文物信息
      addRelic({
        id: result.relicId,
        name: result.relicName,
        avatar: result.relicAvatar,
        dynasty: '',
        origin: '',
        museum: '',
        description: '',
        images: [],
      });

      addConversation(newConversation);

      // 添加文物打招呼消息
      addMessage(newConversation.id, {
        id: `msg_${Date.now()}`,
        conversationId: newConversation.id,
        senderType: 'relic',
        senderId: result.relicId,
        senderName: result.relicName,
        senderAvatar: result.relicAvatar,
        type: 'text',
        content: result.greeting,
        timestamp: Date.now(),
      });

      setUploadModalVisible(false);
      message.success('识别成功！');
    } catch (error) {
      message.error('识别失败，请重试');
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    Modal.confirm({
      title: '确认删除',
      content: '删除后无法恢复，确定要删除这个对话吗？',
      onOk: () => {
        deleteConversation(id);
        deleteConversationMessages(id);
      },
    });
  };

  const formatTime = (timestamp: number) => {
    const date = new Date(timestamp);
    const now = new Date();
    if (date.toDateString() === now.toDateString()) {
      return date.toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
      });
    }
    return date.toLocaleDateString('zh-CN', {
      month: '2-digit',
      day: '2-digit',
    });
  };

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => setUploadModalVisible(true)}
          block
        >
          新建对话
        </Button>
        <Input
          placeholder="搜索对话"
          prefix={<SearchOutlined />}
          value={searchKeyword}
          onChange={(e) => setSearchKeyword(e.target.value)}
          allowClear
          className={styles.search}
        />
      </div>

      <div className={styles.list}>
        {filteredConversations.length === 0 ? (
          <div className={styles.empty}>
            <Empty description="暂无对话" />
            <RecommendRelics />
          </div>
        ) : (
          filteredConversations.map((conv) => (
            <div
              key={conv.id}
              className={`${styles.item} ${
                currentId === conv.id ? styles.active : ''
              }`}
              onClick={() => setCurrentConversation(conv.id)}
            >
              <img
                src={conv.coverImage}
                alt={conv.title}
                className={styles.avatar}
              />
              <div className={styles.content}>
                <div className={styles.title}>{conv.title}</div>
                <div className={styles.summary}>{conv.summary}</div>
              </div>
              <div className={styles.meta}>
                <span className={styles.time}>
                  {formatTime(conv.lastActiveTime)}
                </span>
                <DeleteOutlined
                  className={styles.delete}
                  onClick={(e) => handleDelete(e, conv.id)}
                />
              </div>
            </div>
          ))
        )}
      </div>

      <Modal
        title="上传文物图片"
        open={uploadModalVisible}
        onCancel={() => setUploadModalVisible(false)}
        footer={null}
      >
        <Upload.Dragger
          accept="image/*"
          showUploadList={false}
          beforeUpload={(file) => {
            handleUpload(file);
            return false;
          }}
          disabled={uploading}
        >
          <p className="ant-upload-drag-icon">
            <PlusOutlined style={{ fontSize: 48, color: '#1890ff' }} />
          </p>
          <p className="ant-upload-text">
            {uploading ? '识别中...' : '点击或拖拽图片到此处'}
          </p>
          <p className="ant-upload-hint">支持 JPG、PNG 格式</p>
        </Upload.Dragger>
      </Modal>
    </div>
  );
}
```

### 6.4 聊天区域组件 src/components/ChatArea/index.tsx
```typescript
import { useRef, useEffect } from 'react';
import { Empty } from 'antd';
import { useConversationStore } from '@/stores/conversationStore';
import { useMessageStore } from '@/stores/messageStore';
import { MessageBubble } from './MessageBubble';
import { SystemMessage } from './SystemMessage';
import { InputArea } from '@/components/InputArea';
import { RecommendRelics } from '@/components/RecommendRelics';
import styles from './index.module.css';

export function ChatArea() {
  const listRef = useRef<HTMLDivElement>(null);
  const currentId = useConversationStore((s) => s.currentId);
  const conversations = useConversationStore((s) => s.conversations);
  const getMessages = useMessageStore((s) => s.getMessages);
  const isLimitReached = useMessageStore((s) => s.isLimitReached);

  const currentConversation = conversations.find((c) => c.id === currentId);
  const messages = currentId ? getMessages(currentId) : [];
  const limitReached = currentId ? isLimitReached(currentId) : false;

  // 自动滚动到底部
  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages]);

  if (!currentId || !currentConversation) {
    return (
      <div className={styles.empty}>
        <Empty description="选择一个对话或开始新对话" />
        <RecommendRelics />
      </div>
    );
  }

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <h2 className={styles.title}>{currentConversation.title}</h2>
        <span className={styles.count}>
          {currentConversation.relicIds.length} 位文物
        </span>
      </div>

      <div className={styles.messageList} ref={listRef}>
        {messages.map((msg) =>
          msg.senderType === 'system' ? (
            <SystemMessage key={msg.id} message={msg} />
          ) : (
            <MessageBubble key={msg.id} message={msg} />
          )
        )}

        {limitReached && (
          <div className={styles.limitTip}>
            消息已达上限，请新建对话继续
          </div>
        )}
      </div>

      <InputArea disabled={limitReached} />
    </div>
  );
}
```

### 6.5 消息气泡组件 src/components/ChatArea/MessageBubble.tsx
```typescript
import { useState } from 'react';
import type { UserMessage, RelicMessage } from '@/types';
import styles from './MessageBubble.module.css';

interface Props {
  message: UserMessage | RelicMessage;
}

export function MessageBubble({ message }: Props) {
  const [detailRelicId, setDetailRelicId] = useState<string | null>(null);
  const isUser = message.senderType === 'user';

  const handleAvatarClick = () => {
    if (!isUser && message.senderType === 'relic') {
      window.dispatchEvent(
        new CustomEvent('show-relic-detail', {
          detail: { relicId: message.senderId },
        })
      );
    }
  };

  const renderContent = () => {
    switch (message.type) {
      case 'text':
        return <p className={styles.text}>{message.content}</p>;
      case 'image':
        return (
          <img src={message.content} alt="图片" className={styles.image} />
        );
      case 'video':
        return (
          <video src={message.content} controls className={styles.video} />
        );
      case 'audio':
        return <audio src={message.content} controls className={styles.audio} />;
      default:
        return <p className={styles.text}>{message.content}</p>;
    }
  };

  return (
    <div
      className={`${styles.container} ${isUser ? styles.user : styles.relic}`}
    >
      {!isUser && message.senderType === 'relic' && (
        <img
          src={message.senderAvatar}
          alt={message.senderName}
          className={styles.avatar}
          onClick={handleAvatarClick}
        />
      )}

      <div className={styles.bubble}>
        {!isUser && message.senderType === 'relic' && (
          <span className={styles.name}>{message.senderName}</span>
        )}
        {renderContent()}
        {message.senderType === 'relic' && message.isStreaming && (
          <span className={styles.cursor}>|</span>
        )}
      </div>
    </div>
  );
}
```

### 6.6 输入区域组件 src/components/InputArea/index.tsx
```typescript
import { useState, useRef, useCallback, KeyboardEvent } from 'react';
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
    // 替换 @ 后的内容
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
            autoSize={{ minRows: 1, maxRows: 4 }}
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
```

### 6.7 @ 提及弹出层 src/components/InputArea/MentionPopover.tsx
```typescript
import type { MentionOption } from '@/types';
import styles from './MentionPopover.module.css';

interface Props {
  options: MentionOption[];
  onSelect: (option: MentionOption) => void;
}

export function MentionPopover({ options, onSelect }: Props) {
  return (
    <div className={styles.container}>
      {options.map((option) => (
        <div
          key={option.id}
          className={styles.item}
          onClick={() => onSelect(option)}
        >
          <img src={option.avatar} alt={option.name} className={styles.avatar} />
          <span className={styles.name}>{option.name}</span>
        </div>
      ))}
    </div>
  );
}
```

### 6.8 文物详情弹窗 src/components/RelicDetailModal/index.tsx
```typescript
import { useState, useEffect } from 'react';
import { Modal, Spin, Image } from 'antd';
import { useRelicStore } from '@/stores/relicStore';
import { getRelicDetail } from '@/services/api';
import type { RelicDetail } from '@/types';
import styles from './index.module.css';

export function RelicDetailModal() {
  const [visible, setVisible] = useState(false);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<RelicDetail | null>(null);

  const { getRelic, addRelic } = useRelicStore();

  useEffect(() => {
    const handleShowDetail = async (e: CustomEvent<{ relicId: string }>) => {
      const { relicId } = e.detail;
      setVisible(true);

      // 先检查缓存
      const cached = getRelic(relicId);
      if (cached && cached.description) {
        setDetail(cached);
        return;
      }

      // 请求详情
      setLoading(true);
      try {
        const data = await getRelicDetail(relicId);
        addRelic(data);
        setDetail(data);
      } catch (error) {
        console.error('Failed to fetch relic detail:', error);
      } finally {
        setLoading(false);
      }
    };

    window.addEventListener('show-relic-detail', handleShowDetail as EventListener);
    return () => {
      window.removeEventListener('show-relic-detail', handleShowDetail as EventListener);
    };
  }, [getRelic, addRelic]);

  const handleClose = () => {
    setVisible(false);
    setDetail(null);
  };

  return (
    <Modal
      title={detail?.name || '文物详情'}
      open={visible}
      onCancel={handleClose}
      footer={null}
      width={600}
    >
      {loading ? (
        <div className={styles.loading}>
          <Spin size="large" />
        </div>
      ) : detail ? (
        <div className={styles.content}>
          <div className={styles.header}>
            <img src={detail.avatar} alt={detail.name} className={styles.avatar} />
            <div className={styles.info}>
              <h3 className={styles.name}>{detail.name}</h3>
              <p className={styles.meta}>
                {detail.dynasty && <span>年代：{detail.dynasty}</span>}
                {detail.origin && <span>出土地：{detail.origin}</span>}
                {detail.museum && <span>馆藏：{detail.museum}</span>}
              </p>
            </div>
          </div>

          <div className={styles.description}>
            <h4>历史背景</h4>
            <p>{detail.description}</p>
          </div>

          {detail.images && detail.images.length > 0 && (
            <div className={styles.gallery}>
              <h4>相关图片</h4>
              <Image.PreviewGroup>
                {detail.images.map((img, index) => (
                  <Image
                    key={index}
                    src={img}
                    alt={`${detail.name} ${index + 1}`}
                    width={120}
                    height={120}
                    style={{ objectFit: 'cover', marginRight: 8 }}
                  />
                ))}
              </Image.PreviewGroup>
            </div>
          )}
        </div>
      ) : null}
    </Modal>
  );
}
```

### 6.9 邀请文物弹窗 src/components/InviteRelicModal/index.tsx
```typescript
import { useState, useEffect } from 'react';
import { Modal, Avatar } from 'antd';
import { useConversationStore } from '@/stores/conversationStore';
import { useMessageStore } from '@/stores/messageStore';
import { useRelicStore } from '@/stores/relicStore';
import { getRelicDetail } from '@/services/api';
import styles from './index.module.css';

interface InviteData {
  relicId: string;
  relicName: string;
  relicAvatar: string;
  reason: string;
}

export function InviteRelicModal() {
  const [visible, setVisible] = useState(false);
  const [inviteData, setInviteData] = useState<InviteData | null>(null);

  const currentId = useConversationStore((s) => s.currentId);
  const addRelicToConversation = useConversationStore((s) => s.addRelicToConversation);
  const addMessage = useMessageStore((s) => s.addMessage);
  const addRelic = useRelicStore((s) => s.addRelic);

  useEffect(() => {
    const handleInvite = (e: CustomEvent<InviteData>) => {
      setInviteData(e.detail);
      setVisible(true);
    };

    window.addEventListener('relic-invite', handleInvite as EventListener);
    return () => {
      window.removeEventListener('relic-invite', handleInvite as EventListener);
    };
  }, []);

  const handleAccept = async () => {
    if (!inviteData || !currentId) return;

    // 添加文物到对话
    addRelicToConversation(currentId, inviteData.relicId);

    // 缓存文物基本信息
    addRelic({
      id: inviteData.relicId,
      name: inviteData.relicName,
      avatar: inviteData.relicAvatar,
      dynasty: '',
      origin: '',
      museum: '',
      description: '',
      images: [],
    });

    // 添加系统消息
    addMessage(currentId, {
      id: `msg_${Date.now()}`,
      conversationId: currentId,
      senderType: 'system',
      type: 'system',
      systemType: 'join',
      content: `${inviteData.relicName} 加入了群聊`,
      relicId: inviteData.relicId,
      relicName: inviteData.relicName,
      timestamp: Date.now(),
    });

    // 异步获取详细信息
    getRelicDetail(inviteData.relicId).then(addRelic).catch(console.error);

    setVisible(false);
    setInviteData(null);
  };

  const handleReject = () => {
    setVisible(false);
    setInviteData(null);
    // AI 会自动换话题继续对话
  };

  return (
    <Modal
      title="邀请新文物加入"
      open={visible}
      onOk={handleAccept}
      onCancel={handleReject}
      okText="同意"
      cancelText="拒绝"
      width={400}
    >
      {inviteData && (
        <div className={styles.content}>
          <Avatar src={inviteData.relicAvatar} size={64} />
          <div className={styles.info}>
            <h4>{inviteData.relicName}</h4>
            <p className={styles.reason}>{inviteData.reason}</p>
          </div>
        </div>
      )}
    </Modal>
  );
}
```

### 6.10 推荐文物组件 src/components/RecommendRelics/index.tsx
```typescript
import { Card } from 'antd';
import { useRelicStore } from '@/stores/relicStore';
import { useConversationStore } from '@/stores/conversationStore';
import { useMessageStore } from '@/stores/messageStore';
import styles from './index.module.css';

export function RecommendRelics() {
  const recommendedRelics = useRelicStore((s) => s.recommendedRelics);
  const addRelic = useRelicStore((s) => s.addRelic);
  const addConversation = useConversationStore((s) => s.addConversation);
  const addMessage = useMessageStore((s) => s.addMessage);

  const handleSelect = (relic: { id: string; name: string; avatar: string }) => {
    // 创建新对话
    const newConversation = {
      id: `conv_${Date.now()}`,
      title: `与${relic.name}的对话`,
      summary: `开始与${relic.name}聊天`,
      coverImage: relic.avatar,
      lastActiveTime: Date.now(),
      relicIds: [relic.id],
    };

    // 缓存文物信息
    addRelic({
      id: relic.id,
      name: relic.name,
      avatar: relic.avatar,
      dynasty: '',
      origin: '',
      museum: '',
      description: '',
      images: [],
    });

    addConversation(newConversation);

    // 添加打招呼消息
    addMessage(newConversation.id, {
      id: `msg_${Date.now()}`,
      conversationId: newConversation.id,
      senderType: 'relic',
      senderId: relic.id,
      senderName: relic.name,
      senderAvatar: relic.avatar,
      type: 'text',
      content: `你好！我是${relic.name}，很高兴认识你。有什么想了解的吗？`,
      timestamp: Date.now(),
    });
  };

  if (recommendedRelics.length === 0) return null;

  return (
    <div className={styles.container}>
      <h4 className={styles.title}>推荐文物</h4>
      <div className={styles.grid}>
        {recommendedRelics.map((relic) => (
          <Card
            key={relic.id}
            hoverable
            className={styles.card}
            onClick={() => handleSelect(relic)}
          >
            <img src={relic.avatar} alt={relic.name} className={styles.avatar} />
            <span className={styles.name}>{relic.name}</span>
          </Card>
        ))}
      </div>
    </div>
  );
}
```

---

## 7. 样式文件

### 7.1 src/components/ConversationList/index.module.css
```css
.container {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.header {
  padding: 16px;
  border-bottom: 1px solid #e8e8e8;
}

.search {
  margin-top: 12px;
}

.list {
  flex: 1;
  overflow-y: auto;
}

.empty {
  padding: 24px;
  text-align: center;
}

.item {
  display: flex;
  align-items: center;
  padding: 12px 16px;
  cursor: pointer;
  transition: background 0.2s;
}

.item:hover {
  background: #f0f0f0;
}

.item.active {
  background: #e6f7ff;
}

.avatar {
  width: 48px;
  height: 48px;
  border-radius: 8px;
  object-fit: cover;
  margin-right: 12px;
}

.content {
  flex: 1;
  min-width: 0;
}

.title {
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.summary {
  font-size: 12px;
  color: #999;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.meta {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
}

.time {
  font-size: 12px;
  color: #999;
}

.delete {
  color: #999;
  opacity: 0;
  transition: opacity 0.2s;
}

.item:hover .delete {
  opacity: 1;
}

.delete:hover {
  color: #ff4d4f;
}
```

### 7.2 src/components/ChatArea/index.module.css
```css
.container {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  gap: 24px;
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  border-bottom: 1px solid #e8e8e8;
}

.title {
  margin: 0;
  font-size: 18px;
}

.count {
  font-size: 14px;
  color: #999;
}

.messageList {
  flex: 1;
  overflow-y: auto;
  padding: 16px 24px;
}

.limitTip {
  text-align: center;
  padding: 16px;
  color: #ff4d4f;
  background: #fff2f0;
  border-radius: 8px;
  margin-top: 16px;
}
```

### 7.3 src/components/ChatArea/MessageBubble.module.css
```css
.container {
  display: flex;
  margin-bottom: 16px;
}

.container.user {
  flex-direction: row-reverse;
}

.container.relic {
  flex-direction: row;
}

.avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  object-fit: cover;
  cursor: pointer;
  flex-shrink: 0;
}

.bubble {
  max-width: 60%;
  padding: 12px 16px;
  border-radius: 12px;
  margin: 0 12px;
}

.container.user .bubble {
  background: #1890ff;
  color: #fff;
  border-bottom-right-radius: 4px;
}

.container.relic .bubble {
  background: #f0f0f0;
  border-bottom-left-radius: 4px;
}

.name {
  display: block;
  font-size: 12px;
  color: #666;
  margin-bottom: 4px;
}

.text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.image {
  max-width: 100%;
  max-height: 300px;
  border-radius: 8px;
}

.video {
  max-width: 100%;
  max-height: 300px;
  border-radius: 8px;
}

.audio {
  width: 100%;
}

.cursor {
  animation: blink 1s infinite;
}

@keyframes blink {
  0%, 50% { opacity: 1; }
  51%, 100% { opacity: 0; }
}
```

### 7.4 src/components/InputArea/index.module.css
```css
.container {
  padding: 16px 24px;
  border-top: 1px solid #e8e8e8;
  background: #fff;
}

.inputWrapper {
  display: flex;
  align-items: flex-end;
  gap: 12px;
}

.textarea {
  flex: 1;
  resize: none;
}

.sendBtn,
.stopBtn {
  flex-shrink: 0;
}
```

### 7.5 src/components/InputArea/MentionPopover.module.css
```css
.container {
  max-height: 200px;
  overflow-y: auto;
}

.item {
  display: flex;
  align-items: center;
  padding: 8px 12px;
  cursor: pointer;
  transition: background 0.2s;
}

.item:hover {
  background: #f0f0f0;
}

.avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  margin-right: 8px;
}

.name {
  font-size: 14px;
}
```

---

## 8. 配置文件

### 8.1 vite.config.ts
```typescript
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
    },
  },
});
```

### 8.2 tsconfig.json
```json
{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "baseUrl": ".",
    "paths": {
      "@/*": ["src/*"]
    }
  },
  "include": ["src"],
  "references": [{ "path": "./tsconfig.node.json" }]
}
```

### 8.3 .env.example
```
VITE_API_BASE_URL=/api
```

---

## 9. 实现步骤清单

### Phase 1: 项目搭建
- [ ] 初始化 Vite + React + TypeScript 项目
- [ ] 安装依赖（zustand, antd, axios）
- [ ] 配置路径别名和代理
- [ ] 创建目录结构

### Phase 2: 基础架构
- [ ] 实现类型定义 (types/index.ts)
- [ ] 实现状态管理 (stores/*)
- [ ] 实现 API 服务层 (services/*)
- [ ] 实现自定义 Hooks (hooks/*)

### Phase 3: 核心组件
- [ ] 实现主布局 (App.tsx)
- [ ] 实现对话列表 (ConversationList)
- [ ] 实现聊天区域 (ChatArea)
- [ ] 实现输入区域 (InputArea)

### Phase 4: 功能完善
- [ ] 实现流式消息输出
- [ ] 实现 @ 提及功能
- [ ] 实现文物详情弹窗
- [ ] 实现邀请文物弹窗
- [ ] 实现推荐文物功能

### Phase 5: 优化与测试
- [ ] 样式调优
- [ ] 错误处理完善
- [ ] localStorage 容量管理
- [ ] 联调测试

---

## 10. 与后端对接注意事项

1. **流式响应格式**：确认使用 SSE 格式，每行以 `data: ` 开头
2. **图片上传**：使用 `multipart/form-data` 格式
3. **文物 ID 规范**：确认 ID 格式和生成规则
4. **错误码约定**：统一错误响应格式
5. **跨域配置**：开发环境使用 Vite 代理，生产环境需后端配置 CORS
