# 任务列表 02 - 类型定义与状态管理

## Task 2.1 ✅
**描述**: 创建 src/types/index.ts，定义基础类型 MessageType、SenderType、SystemMessageType
**文件**: src/types/index.ts
**内容**:
```typescript
export type MessageType = 'text' | 'image' | 'audio' | 'video' | 'system';
export type SenderType = 'user' | 'relic';
export type SystemMessageType = 'join' | 'leave' | 'limit_reached';
```
**验收标准**: 文件创建成功，包含三个类型定义

---

## Task 2.2 ✅
**描述**: 在 src/types/index.ts 中添加文物相关接口 RelicDetail、RelicBrief
**文件**: src/types/index.ts
**追加内容**:
```typescript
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
```
**验收标准**: 文件包含 RelicDetail 和 RelicBrief 接口定义

---

## Task 2.3 ✅
**描述**: 在 src/types/index.ts 中添加对话相关接口 ConversationItem
**文件**: src/types/index.ts
**追加内容**:
```typescript
export interface ConversationItem {
  id: string;
  title: string;
  summary: string;
  coverImage: string;
  lastActiveTime: number;
  relicIds: string[];
}
```
**验收标准**: 文件包含 ConversationItem 接口定义

---

## Task 2.4 ✅
**描述**: 在 src/types/index.ts 中添加消息相关接口 BaseMessage、UserMessage、RelicMessage、SystemMessage、Message
**文件**: src/types/index.ts
**追加内容**:
```typescript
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
```
**验收标准**: 文件包含所有消息相关接口定义

---

## Task 2.5 ✅
**描述**: 在 src/types/index.ts 中添加 API 相关接口 RecognizeResponse、SendMessageRequest、StreamChunk、MentionOption
**文件**: src/types/index.ts
**追加内容**:
```typescript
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

export interface MentionOption {
  id: string;
  name: string;
  avatar: string;
}
```
**验收标准**: 文件包含所有 API 相关接口定义

---

## Task 2.6 ✅
**描述**: 创建 src/stores/conversationStore.ts，实现对话状态管理
**文件**: src/stores/conversationStore.ts
**内容**: 参考 plan.md 3.1 节完整代码
**验收标准**: 文件创建成功，导出 useConversationStore hook

---

## Task 2.7 ✅
**描述**: 创建 src/stores/messageStore.ts，实现消息状态管理
**文件**: src/stores/messageStore.ts
**内容**: 参考 plan.md 3.2 节完整代码
**验收标准**: 文件创建成功，导出 useMessageStore hook

---

## Task 2.8 ✅
**描述**: 创建 src/stores/relicStore.ts，实现文物状态管理
**文件**: src/stores/relicStore.ts
**内容**: 参考 plan.md 3.3 节完整代码
**验收标准**: 文件创建成功，导出 useRelicStore hook

---

## Task 2.9 ✅
**描述**: 创建 src/services/api.ts，实现 axios 实例和基础 API 函数
**文件**: src/services/api.ts
**内容**: 参考 plan.md 4.1 节完整代码
**验收标准**: 文件创建成功，导出 recognizeRelic、getRelicDetail、getRecommendedRelics、stopGeneration 函数

---

## Task 2.10 ✅
**描述**: 创建 src/services/stream.ts，实现流式消息处理
**文件**: src/services/stream.ts
**内容**: 参考 plan.md 4.2 节完整代码
**验收标准**: 文件创建成功，导出 StreamController 类和 streamController 单例
