# 文物群聊对话系统 - 技术规格说明书

## 1. 项目概述

### 1.1 产品定位
面向博物馆参观者的文物拟人化群聊系统，用户通过上传文物图片发起对话，与拟人化的文物进行互动交流，了解文物的历史背景和典故。

### 1.2 核心特性
- 图片识别启动对话
- 文物拟人化群聊
- 多文物协同对话
- 流式消息输出

---

## 2. 技术栈

| 类别 | 选型 |
|------|------|
| 框架 | React 18 + TypeScript |
| 状态管理 | Zustand |
| UI 组件库 | Ant Design |
| 样式方案 | CSS Modules / Tailwind CSS |
| HTTP 客户端 | Axios |
| 构建工具 | Vite |

---

## 3. 页面结构与布局

### 3.1 整体布局
```
+------------------+------------------------------------+
|                  |                                    |
|   对话列表        |           聊天区域                  |
|   (1/6 宽度)     |           (5/6 宽度)                |
|                  |                                    |
+------------------+------------------------------------+
```

### 3.2 页面组成
- **对话列表区**：左侧，占页面宽度 1/6
- **聊天区域**：右侧，占页面宽度 5/6
- **文物详情弹窗**：点击文物头像触发
- **新文物邀请弹窗**：AI 建议拉入新文物时触发

---

## 4. 功能模块详细设计

### 4.1 对话列表模块

#### 4.1.1 功能点
| 功能 | 描述 |
|------|------|
| 新建对话 | 顶部按钮，点击后上传文物图片 |
| 对话列表 | 展示历史对话，按最近活跃时间排序 |
| 搜索 | 支持按对话标题搜索 |
| 删除 | 支持删除单个对话 |
| 推荐文物 | 首次访问时展示推荐文物，可直接开始聊天 |

#### 4.1.2 列表项展示
```typescript
interface ConversationItem {
  id: string;
  title: string;           // 由识别 API 生成
  summary: string;         // 由识别 API 生成
  coverImage: string;      // 主文物图片
  lastActiveTime: number;  // 最近活跃时间戳
  unreadCount?: number;    // 未读消息数（可选）
}
```

#### 4.1.3 交互流程
```
[新建对话] → 上传图片 → 调用识别 API → 创建对话 → 文物主动打招呼
```

### 4.2 聊天区域模块

#### 4.2.1 消息类型
```typescript
type MessageType = 'text' | 'image' | 'audio' | 'video' | 'system';

interface Message {
  id: string;
  conversationId: string;
  senderId: string;        // 用户 ID 或文物 ID
  senderType: 'user' | 'relic';
  senderName: string;
  senderAvatar: string;
  type: MessageType;
  content: string;         // 文本内容或媒体 URL
  timestamp: number;
  isStreaming?: boolean;   // 是否正在流式输出
}

// 系统消息（如：xxx 加入了群聊）
interface SystemMessage extends Message {
  type: 'system';
  systemType: 'join' | 'leave' | 'limit_reached';
}
```

#### 4.2.2 消息展示规则
- 用户消息：右侧气泡
- 文物消息：左侧气泡，显示头像和名称
- 系统消息：居中灰色文字
- 流式输出：显示打字光标动画

#### 4.2.3 消息上限
- 单个对话最多 500 条消息
- 达到上限时显示系统提示，引导用户新建对话

### 4.3 输入区域模块

#### 4.3.1 功能点
| 功能 | 描述 |
|------|------|
| 文本输入 | 多行文本框，Enter 发送，Shift+Enter 换行 |
| @ 提及 | 输入 @ 弹出当前对话中的文物列表 |
| 媒体发送 | 支持发送图片、语音、视频（优先实现文本） |
| 停止生成 | 流式输出时显示，点击打断当前输出 |

#### 4.3.2 @ 提及交互
```
用户输入 "@" → 弹出文物选择列表 → 选择文物 → 插入 "@文物名称 "
```

#### 4.3.3 输入状态管理
```typescript
interface InputState {
  content: string;
  mentionedRelics: string[];  // 被 @ 的文物 ID 列表
  isDisabled: boolean;        // 流式输出时禁用
}
```

### 4.4 流式输出模块

#### 4.4.1 输出规则
- 严格按顺序输出，一个文物说完另一个才开始
- 输出过程中输入框禁用
- 支持点击"停止生成"按钮打断

#### 4.4.2 打断流程
```
[停止生成] → 中断当前流 → 启用输入框 → 用户可发送新消息
```

#### 4.4.3 技术实现
- 使用 `fetch` + `ReadableStream` 处理流式响应
- 或使用 `EventSource` (SSE) 方案

### 4.5 新文物邀请模块

#### 4.5.1 触发条件
- AI 在对话中判断需要引入其他文物

#### 4.5.2 交互流程
```
AI 建议邀请 → 弹窗确认 → 用户同意 → 系统消息"xxx 加入了群聊" → 新文物打招呼
                      → 用户拒绝 → AI 换话题继续对话
```

#### 4.5.3 弹窗设计
```typescript
interface InviteRelicModal {
  relicId: string;
  relicName: string;
  relicAvatar: string;
  reason: string;  // AI 给出的邀请理由
}
```

### 4.6 文物详情弹窗

#### 4.6.1 触发方式
- 点击聊天区域中的文物头像

#### 4.6.2 展示内容
```typescript
interface RelicDetail {
  id: string;
  name: string;
  avatar: string;
  dynasty: string;        // 年代
  origin: string;         // 出土地点
  museum: string;         // 所属博物馆
  description: string;    // 历史背景介绍
  images: string[];       // 相关图片
}
```

---

## 5. 数据存储

### 5.1 本地存储方案
使用 `localStorage` 存储对话数据（无需登录）。

### 5.2 存储结构
```typescript
interface LocalStorage {
  conversations: ConversationItem[];
  messages: Record<string, Message[]>;  // conversationId -> messages
  relics: Record<string, RelicDetail>;  // relicId -> detail (缓存)
}
```

### 5.3 存储限制
- 定期清理超过 30 天未活跃的对话
- 单个对话消息超过 500 条时提示新建

---

## 6. API 接口设计

### 6.1 接口列表

| 接口 | 方法 | 描述 |
|------|------|------|
| `/api/relic/recognize` | POST | 上传图片识别文物 |
| `/api/relic/detail/{id}` | GET | 获取文物详情 |
| `/api/relic/recommend` | GET | 获取推荐文物列表 |
| `/api/chat/send` | POST | 发送消息（流式响应） |
| `/api/chat/stop` | POST | 停止当前生成 |

### 6.2 关键接口定义

#### 6.2.1 图片识别
```typescript
// POST /api/relic/recognize
// Request
interface RecognizeRequest {
  image: File;
}

// Response
interface RecognizeResponse {
  relicId: string;
  relicName: string;
  relicAvatar: string;
  title: string;      // 对话标题
  summary: string;    // 对话摘要
  greeting: string;   // 文物打招呼语
}
```

#### 6.2.2 发送消息
```typescript
// POST /api/chat/send
// Request
interface SendMessageRequest {
  conversationId: string;
  content: string;
  type: MessageType;
  mentionedRelics?: string[];
}

// Response (Stream)
interface StreamChunk {
  type: 'content' | 'invite' | 'done';
  senderId?: string;
  content?: string;
  inviteRelic?: {
    relicId: string;
    relicName: string;
    reason: string;
  };
}
```

---

## 7. 组件结构

```
src/
├── components/
│   ├── ConversationList/
│   │   ├── index.tsx
│   │   ├── ConversationItem.tsx
│   │   ├── SearchBar.tsx
│   │   └── NewChatButton.tsx
│   ├── ChatArea/
│   │   ├── index.tsx
│   │   ├── MessageList.tsx
│   │   ├── MessageBubble.tsx
│   │   ├── SystemMessage.tsx
│   │   └── StreamingIndicator.tsx
│   ├── InputArea/
│   │   ├── index.tsx
│   │   ├── MentionPopover.tsx
│   │   ├── MediaUploader.tsx
│   │   └── StopButton.tsx
│   ├── RelicDetailModal/
│   │   └── index.tsx
│   ├── InviteRelicModal/
│   │   └── index.tsx
│   └── RecommendRelics/
│       └── index.tsx
├── stores/
│   ├── conversationStore.ts
│   ├── messageStore.ts
│   └── relicStore.ts
├── services/
│   ├── api.ts
│   └── stream.ts
├── hooks/
│   ├── useStreamMessage.ts
│   └── useMention.ts
├── types/
│   └── index.ts
└── utils/
    └── storage.ts
```

---

## 8. 状态管理设计

### 8.1 Zustand Store 结构

```typescript
// conversationStore.ts
interface ConversationStore {
  conversations: ConversationItem[];
  currentId: string | null;
  searchKeyword: string;

  setCurrentConversation: (id: string) => void;
  addConversation: (conv: ConversationItem) => void;
  deleteConversation: (id: string) => void;
  updateLastActive: (id: string) => void;
  setSearchKeyword: (keyword: string) => void;
}

// messageStore.ts
interface MessageStore {
  messages: Record<string, Message[]>;
  streamingMessageId: string | null;

  addMessage: (conversationId: string, message: Message) => void;
  updateStreamingContent: (messageId: string, content: string) => void;
  stopStreaming: () => void;
}

// relicStore.ts
interface RelicStore {
  relics: Record<string, RelicDetail>;
  currentConversationRelics: string[];  // 当前对话中的文物 ID

  addRelic: (relic: RelicDetail) => void;
  addRelicToConversation: (relicId: string) => void;
}
```

---

## 9. 错误处理

### 9.1 错误类型
| 错误场景 | 处理方式 |
|---------|---------|
| 图片上传失败 | Toast 提示，允许重试 |
| 识别失败 | Toast 提示"无法识别该文物" |
| 消息发送失败 | 消息气泡显示重试按钮 |
| 流式连接断开 | Toast 提示，自动重连 |
| 网络异常 | 全局 Toast 提示 |

### 9.2 实现方式
使用 Ant Design 的 `message` 组件统一处理错误提示。

---

## 10. 首次访问体验

### 10.1 空状态设计
```
+------------------+------------------------------------+
|                  |                                    |
|  [+ 新建对话]    |     欢迎来到文物世界！              |
|                  |                                    |
|  ─────────────   |     选择一件文物开始对话：          |
|                  |                                    |
|  推荐文物：       |     [文物卡片1] [文物卡片2] ...    |
|  · 青铜鼎        |                                    |
|  · 玉琮          |                                    |
|  · ...           |                                    |
|                  |                                    |
+------------------+------------------------------------+
```

### 10.2 推荐文物卡片
点击推荐文物卡片直接创建对话，无需上传图片。

---

## 11. 待确认事项

| 序号 | 问题 | 状态 |
|------|------|------|
| 1 | 流式输出的具体 API 协议（SSE/WebSocket/Fetch Stream） | 待与后端确认 |
| 2 | 文物头像和详情的图片 CDN 地址格式 | 待与后端确认 |
| 3 | localStorage 存储容量限制的降级策略 | 待确认 |

---

## 12. 版本规划

### MVP 版本
- [x] 对话列表基础功能
- [x] 文本消息收发
- [x] 流式输出
- [x] @ 提及功能
- [x] 文物详情弹窗
- [x] 新文物邀请流程

### 后续迭代
- [ ] 图片/语音/视频消息
- [ ] 对话导出功能
- [ ] 更丰富的文物互动动画
