# 任务列表 03 - 自定义 Hooks 与主布局

## Task 3.1 ✅
**描述**: 创建 src/hooks/useStreamMessage.ts，实现流式消息发送 hook
**文件**: src/hooks/useStreamMessage.ts
**内容**: 参考 plan.md 5.1 节完整代码
**验收标准**: 文件创建成功，导出 useStreamMessage hook，返回 sendMessage、stopStreaming、isStreaming

---

## Task 3.2 ✅
**描述**: 创建 src/hooks/useMention.ts，实现 @ 提及功能 hook
**文件**: src/hooks/useMention.ts
**内容**: 参考 plan.md 5.2 节完整代码
**验收标准**: 文件创建成功，导出 useMention hook

---

## Task 3.3 ✅
**描述**: 创建 src/App.module.css，实现主布局样式
**文件**: src/App.module.css
**内容**:
```css
.container {
  display: flex;
  height: 100vh;
  width: 100vw;
  overflow: hidden;
}

.sidebar {
  width: 16.666%;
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
**验收标准**: 文件创建成功，包含 container、sidebar、main 样式类

---

## Task 3.4 ✅
**描述**: 修改 src/App.tsx，实现主布局组件
**文件**: src/App.tsx
**内容**: 参考 plan.md 6.1 节完整代码
**验收标准**: App 组件包含 ConfigProvider、ConversationList、ChatArea、RelicDetailModal、InviteRelicModal

---

## Task 3.5 ✅
**描述**: 创建 src/components/ConversationList/index.module.css
**文件**: src/components/ConversationList/index.module.css
**内容**: 参考 plan.md 7.1 节完整代码
**验收标准**: 文件创建成功，包含对话列表所有样式类

---

## Task 3.6 ✅
**描述**: 创建 src/components/ConversationList/index.tsx，实现对话列表组件
**文件**: src/components/ConversationList/index.tsx
**内容**: 参考 plan.md 6.3 节完整代码
**验收标准**: 文件创建成功，导出 ConversationList 组件，包含新建对话、搜索、列表展示、删除功能

---

## Task 3.7 ✅
**描述**: 创建 src/components/ChatArea/index.module.css
**文件**: src/components/ChatArea/index.module.css
**内容**: 参考 plan.md 7.2 节完整代码
**验收标准**: 文件创建成功，包含聊天区域所有样式类

---

## Task 3.8 ✅
**描述**: 创建 src/components/ChatArea/MessageBubble.module.css
**文件**: src/components/ChatArea/MessageBubble.module.css
**内容**: 参考 plan.md 7.3 节完整代码
**验收标准**: 文件创建成功，包含消息气泡所有样式类和光标闪烁动画

---

## Task 3.9 ✅
**描述**: 创建 src/components/ChatArea/SystemMessage.tsx，实现系统消息组件
**文件**: src/components/ChatArea/SystemMessage.tsx
**内容**:
```typescript
import type { SystemMessage as SystemMessageType } from '@/types';
import styles from './SystemMessage.module.css';

interface Props {
  message: SystemMessageType;
}

export function SystemMessage({ message }: Props) {
  return (
    <div className={styles.container}>
      <span className={styles.text}>{message.content}</span>
    </div>
  );
}
```
**验收标准**: 文件创建成功，导出 SystemMessage 组件

---

## Task 3.10 ✅
**描述**: 创建 src/components/ChatArea/SystemMessage.module.css
**文件**: src/components/ChatArea/SystemMessage.module.css
**内容**:
```css
.container {
  display: flex;
  justify-content: center;
  margin: 16px 0;
}

.text {
  font-size: 12px;
  color: #999;
  background: #f5f5f5;
  padding: 4px 12px;
  border-radius: 12px;
}
```
**验收标准**: 文件创建成功，包含系统消息样式
